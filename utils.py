"""CSV storage and rule-based support helpers for TravelOps Lite."""

from __future__ import annotations

import logging
import math
import os
import re
import shutil
import tempfile
import time
from collections.abc import Callable, Iterator, MutableMapping
from contextlib import contextmanager
from datetime import datetime, timedelta
from io import BytesIO
from pathlib import Path
from typing import Any

import pandas as pd

BOOKING_COLUMNS = [
    "booking_id",
    "customer_name",
    "travel_agent",
    "supplier_name",
    "service_type",
    "destination",
    "booking_date",
    "travel_date",
    "booking_amount",
    "booking_status",
    "payment_status",
    "voucher_status",
    "supplier_confirmation",
    "remarks",
]
TICKET_COLUMNS = [
    "ticket_id",
    "booking_id",
    "customer_name",
    "complaint_text",
    "complaint_category",
    "priority",
    "suggested_action",
    "suggested_response",
    "ticket_status",
    "created_at",
    "updated_at",
    "resolved_at",
]
CATEGORIES = [
    "Booking Failure",
    "Refund Request",
    "Payment Issue",
    "Voucher Delay",
    "Supplier Delay",
    "General Inquiry",
]
PRIORITIES = ["Low", "Medium", "High"]
TICKET_STATUSES = ["Open", "In Progress", "Escalated", "Resolved"]
BOOKING_STATUSES = ["Confirmed", "Pending", "Escalated"]
PAYMENT_STATUSES = ["Paid", "Pending"]
VOUCHER_STATUSES = ["Issued", "Pending"]
SUPPLIER_STATUSES = ["Confirmed", "Awaiting"]
SERVICE_TYPES = ["Hotel", "Flight", "Holiday Package"]
LOGGER = logging.getLogger(__name__)


class DataError(ValueError):
    """A safe, user-facing validation or storage error."""


def write_operations_enabled() -> bool:
    """Allow persistent edits only when an operator explicitly enables them."""
    value = os.getenv("TRAVELOPS_ALLOW_WRITES", "").strip().lower()
    return value in {"1", "true", "yes"}


def require_write_operations() -> None:
    """Protect deployed demo data from anonymous shared-session edits."""
    if not write_operations_enabled():
        raise DataError("This public demo is read-only. Persistent changes are disabled.")


@contextmanager
def file_lock(path: Path, timeout: float = 5.0) -> Iterator[None]:
    """Lock a stable sidecar file across processes; the OS releases locks on exit."""
    path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = path.with_suffix(path.suffix + ".lock")
    with lock_path.open("a+b") as handle:
        if handle.seek(0, os.SEEK_END) == 0:
            handle.write(b"0")
            handle.flush()
        deadline = time.monotonic() + timeout
        while True:
            try:
                handle.seek(0)
                if os.name == "nt":
                    import msvcrt

                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise DataError("Data is busy. Please retry in a few seconds.") from None
                time.sleep(0.05)
        try:
            yield
        finally:
            if os.name == "nt":
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def backup_csv(path: Path) -> Path:
    """Copy original bytes to a unique local backup before migration or reset."""
    directory = path.parent.parent / "backups"
    directory.mkdir(exist_ok=True)
    destination = directory / f"{path.stem}-{datetime.now():%Y%m%d-%H%M%S-%f}.csv"
    shutil.copy2(path, destination)
    return destination


def _atomic_write(frame: pd.DataFrame, path: Path) -> None:
    """Write and flush a sibling temporary file, then atomically replace the target."""
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="",
            dir=path.parent,
            prefix=".travelops-",
            suffix=".tmp",
            delete=False,
        ) as handle:
            temporary = Path(handle.name)
            frame.to_csv(handle, index=False)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def validate_frame(frame: pd.DataFrame, columns: list[str]) -> None:
    """Reject structural corruption rather than dropping or inventing business data."""
    if not set(columns).issubset(frame.columns):
        raise DataError("CSV columns do not match the expected schema. Restore a valid backup.")
    for identifier in ("booking_id", "ticket_id", "complaint_id"):
        # Ticket booking_id is a foreign key and may legitimately repeat.
        if identifier not in frame or (identifier == "booking_id" and "ticket_id" in frame):
            continue
        values = frame[identifier].astype(str).str.strip()
        if values.eq("").any() or values.duplicated().any():
            raise DataError("CSV contains missing or duplicate record IDs.")
    enums = {
        "booking_status": BOOKING_STATUSES,
        "payment_status": PAYMENT_STATUSES,
        "voucher_status": VOUCHER_STATUSES,
        "supplier_confirmation": SUPPLIER_STATUSES,
        "service_type": SERVICE_TYPES,
        "ticket_status": TICKET_STATUSES,
        "complaint_category": CATEGORIES,
        "priority": PRIORITIES,
        "expected_category": CATEGORIES,
        "expected_priority": PRIORITIES,
    }
    for column, options in enums.items():
        if column in frame and not frame[column].isin(options).all():
            raise DataError(f"CSV contains an unsupported {column.replace('_', ' ')}.")
    if "ticket_id" in frame:
        for column in ("booking_id", "customer_name", "complaint_text"):
            if frame[column].astype(str).str.strip().eq("").any():
                raise DataError("Ticket data is missing a booking, customer or complaint.")
    if "booking_amount" in frame:
        amounts = pd.to_numeric(frame["booking_amount"], errors="coerce")
        if not amounts.map(
            lambda value: pd.notna(value) and math.isfinite(value) and value > 0
        ).all():
            raise DataError("CSV contains an invalid booking amount.")
        for record in frame.to_dict("records"):
            if validate_booking(record, set()):
                raise DataError("CSV contains invalid booking fields or dates.")
    numeric_columns = [column for column in frame if column.endswith(("_minutes", "_percent"))]
    for column in numeric_columns:
        values = pd.to_numeric(frame[column], errors="coerce")
        if not values.map(lambda value: pd.notna(value) and math.isfinite(value)).all():
            raise DataError("Benchmark data contains an invalid numeric measurement.")
        if ("trial" in column or column.startswith("average_")) and not values.gt(0).all():
            raise DataError("Benchmark trial times must be positive.")


def _read_csv(path: Path, columns: list[str]) -> pd.DataFrame:
    if not path.exists() or path.stat().st_size == 0:
        return pd.DataFrame(columns=columns)
    try:
        frame = pd.read_csv(path, keep_default_na=False, dtype=str)
    except (pd.errors.ParserError, pd.errors.EmptyDataError, UnicodeError):
        raise DataError(
            "CSV cannot be read. No data was changed; restore a valid backup."
        ) from None
    # The sole supported legacy migration adds an unknown historical resolution time.
    legacy = "resolved_at" in columns and "resolved_at" not in frame
    if legacy:
        frame["resolved_at"] = ""
    validate_frame(frame, columns)
    if legacy:
        backup_csv(path)
        _atomic_write(frame, path)
        LOGGER.info("Migrated ticket schema; historical resolution times left unknown")
    if "booking_amount" in frame:
        frame["booking_amount"] = pd.to_numeric(frame["booking_amount"])
    for column in frame:
        if column.endswith(("_minutes", "_percent")):
            frame[column] = pd.to_numeric(frame[column])
    return frame


def load_csv(path: Path, columns: list[str]) -> pd.DataFrame:
    """Load under the same lock as writers; missing/zero-byte datasets are empty."""
    with file_lock(path):
        return _read_csv(path, columns)


def save_csv(frame: pd.DataFrame, path: Path, columns: list[str]) -> None:
    """Replace a complete dataset atomically; use mutate_csv for application edits."""
    require_write_operations()
    with file_lock(path):
        validate_frame(frame, columns)
        _atomic_write(frame, path)


def mutate_csv(
    path: Path, columns: list[str], change: Callable[[pd.DataFrame], pd.DataFrame]
) -> None:
    """Keep read, validation, modification and replacement inside one OS lock."""
    require_write_operations()
    with file_lock(path):
        frame = change(_read_csv(path, columns))
        validate_frame(frame, columns)
        _atomic_write(frame, path)
        LOGGER.info("CSV transaction committed")


def append_record(path: Path, columns: list[str], record: dict[str, Any]) -> None:
    if any(len(str(value)) > 5000 for value in record.values()):
        raise DataError("Fields cannot exceed 5,000 characters.")

    def change(current: pd.DataFrame) -> pd.DataFrame:
        # Reject exact replays (including benchmark submissions) without inventing IDs.
        for existing in current.to_dict("records"):
            if all(str(existing.get(key, "")) == str(value) for key, value in record.items()):
                raise DataError("This record was already saved.")
        new_row = pd.DataFrame([record]).reindex(columns=current.columns, fill_value="")
        if current.empty:
            return new_row
        return pd.concat([current, new_row], ignore_index=True)

    mutate_csv(path, columns, change)


def update_record(
    path: Path,
    columns: list[str],
    identifier: str,
    record_id: str,
    changes: dict[str, Any],
    expected: dict[str, Any],
) -> None:
    """Edit one fresh row; reject stale form submissions instead of losing updates."""

    def change(current: pd.DataFrame) -> pd.DataFrame:
        target = current[identifier].eq(record_id)
        if int(target.sum()) != 1:
            raise DataError("Record no longer exists or its ID is invalid. Refresh the page.")
        existing = current.loc[target].iloc[0]
        if any(str(existing.get(key, "")) != str(value) for key, value in expected.items()):
            raise DataError("This record changed in another session. Refresh before saving.")
        values = dict(changes)
        if any(len(str(value)) > 5000 for value in values.values()):
            raise DataError("Fields cannot exceed 5,000 characters.")
        if "ticket_status" in values:
            if values["ticket_status"] == "Resolved" and existing["ticket_status"] != "Resolved":
                created = parse_timestamp(existing.get("created_at"))
                finished = parse_timestamp(values.get("updated_at"))
                if pd.isna(created) or pd.isna(finished) or finished < created:
                    raise DataError("Correct the ticket creation time before resolving it.")
            values["resolved_at"] = resolution_timestamp(
                existing, values["ticket_status"], values["updated_at"]
            )
        for key, value in values.items():
            current.loc[target, key] = value
        return current

    mutate_csv(path, columns, change)


def resolution_timestamp(ticket: Any, status: str, now: str) -> str:
    """Reopening clears resolution; re-resolution measures from original creation."""
    if status != "Resolved":
        return ""
    if ticket.get("ticket_status") == "Resolved":
        return str(ticket.get("resolved_at", ""))
    return now


def literal_search(frame: pd.DataFrame, query: str) -> pd.DataFrame:
    if not query.strip() or frame.empty:
        return frame.copy()
    matches = (
        frame.fillna("")
        .astype(str)
        .apply(lambda column: column.str.contains(query.strip(), case=False, regex=False, na=False))
    )
    return frame.loc[matches.any(axis=1)].copy()


def sync_complaint_draft(state: MutableMapping, booking_id: str, customer: str, text: str) -> None:
    """Invalidate editable suggestions when their booking/customer/text inputs change."""
    context = (booking_id, customer, text)
    if state.get("draft_context") != context:
        suggestion = classify_complaint(text, customer)
        for field in ("category", "priority", "action", "response"):
            state[f"draft_{field}"] = suggestion[field]
        state["draft_context"] = context


def next_id(frame: pd.DataFrame, prefix: str) -> str:
    """Generate the next readable ID without reusing an existing CSV ID."""
    numbers: list[int] = []
    if not frame.empty:
        for value in frame.iloc[:, 0].astype(str):
            tail = value.rsplit("-", 1)[-1]
            if tail.isdigit():
                numbers.append(int(tail))
    return f"{prefix}-{max(numbers, default=1000) + 1:04d}"


def validate_booking(record: dict[str, Any], existing_ids: set[str]) -> list[str]:
    """Return user-facing validation messages for a booking form submission."""
    errors: list[str] = []
    required = ["booking_id", "customer_name", "travel_agent", "supplier_name", "destination"]
    for field in required:
        if not str(record.get(field, "")).strip():
            errors.append(f"{field.replace('_', ' ').title()} is required.")
    if str(record.get("booking_id", "")).strip() in existing_ids:
        errors.append("Booking ID already exists. Generate a new ID.")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", str(record.get("booking_id", ""))):
        errors.append("Booking ID must contain 1-64 letters, digits, hyphens or underscores.")
    try:
        amount = float(record.get("booking_amount", ""))
        if not math.isfinite(amount) or amount <= 0:
            raise ValueError
    except (ValueError, TypeError):
        errors.append("Booking amount must be a finite number greater than zero.")
    booked = parse_timestamp(record.get("booking_date"))
    travel = parse_timestamp(record.get("travel_date"))
    if pd.isna(booked) or pd.isna(travel):
        errors.append("Booking and travel dates must be valid dates.")
    elif travel < booked:
        errors.append("Travel date cannot be before booking date.")
    for field, options in {
        "booking_status": BOOKING_STATUSES,
        "payment_status": PAYMENT_STATUSES,
        "voucher_status": VOUCHER_STATUSES,
        "supplier_confirmation": SUPPLIER_STATUSES,
        "service_type": SERVICE_TYPES,
    }.items():
        if record.get(field) not in options:
            errors.append(f"Choose a supported {field.replace('_', ' ')}.")
    if any(len(str(value)) > 5000 for value in record.values()):
        errors.append("Fields cannot exceed 5,000 characters.")
    return errors


def classify_complaint(text: str, customer_name: str) -> dict[str, str]:
    """Rule-based keyword classifier; it does not approve refunds or send messages."""
    normalized = text.lower()
    rules = [
        (
            "Refund Request",
            ["refund", "cancel", "cancellation", "money back"],
            "High",
            "Review cancellation terms and route the request to the refunds team.",
        ),
        (
            "Payment Issue",
            ["payment", "paid", "charged", "card", "upi", "transaction"],
            "High",
            "Verify the payment reference with finance before any booking change.",
        ),
        (
            "Voucher Delay",
            ["voucher", "ticket", "itinerary", "e-ticket"],
            "Medium",
            "Check voucher generation status and send for supplier follow-up if pending.",
        ),
        (
            "Supplier Delay",
            ["supplier", "hotel", "airline", "confirmation", "confirm"],
            "High",
            "Contact the supplier operations queue and record the confirmation deadline.",
        ),
        (
            "Booking Failure",
            ["failed", "failure", "not booked", "unable", "error"],
            "High",
            "Check the booking record and escalate to the relevant supplier or operations lead.",
        ),
    ]
    category, priority, action = (
        "General Inquiry",
        "Low",
        "Review the booking details and respond with the requested information.",
    )
    for candidate, keywords, candidate_priority, candidate_action in rules:
        if any(keyword in normalized for keyword in keywords):
            category, priority, action = candidate, candidate_priority, candidate_action
            break
    response = (
        f"Dear {customer_name},\n\nThank you for contacting TravelOps. We have logged your request and our operations team is reviewing it. "
        "We will update you after the next operational check.\n\nRegards,\nTravelOps Support"
    )
    return {"category": category, "priority": priority, "action": action, "response": response}


def parse_timestamp(value: Any) -> pd.Timestamp:
    """Interpret naive legacy timestamps in India time; normalize aware input too."""
    try:
        timestamp = pd.to_datetime(value, errors="coerce")
        if pd.isna(timestamp):
            return pd.NaT
        if timestamp.tzinfo is None:
            return timestamp.tz_localize("Asia/Kolkata")
        return timestamp.tz_convert("Asia/Kolkata")
    except (ValueError, TypeError, OverflowError):
        return pd.NaT


def local_now() -> pd.Timestamp:
    return pd.Timestamp.now(tz="Asia/Kolkata")


def ticket_is_overdue(ticket: pd.Series, now: datetime | None = None) -> bool:
    """Demonstration SLA: unresolved tickets become overdue 24 hours after creation."""
    if ticket.get("ticket_status") == "Resolved":
        return False
    created = parse_timestamp(ticket.get("created_at"))
    reference = parse_timestamp(now) if now is not None else local_now()
    return bool(pd.notna(created) and created < reference - timedelta(hours=24))


def add_sla_flags(tickets: pd.DataFrame) -> pd.DataFrame:
    result = tickets.copy()

    def flag(row: pd.Series) -> str:
        if row.get("ticket_status") == "Resolved":
            return "Resolved"
        created = parse_timestamp(row.get("created_at"))
        if pd.isna(created) or created > local_now():
            return "Unknown timestamp"
        return "Overdue" if ticket_is_overdue(row) else "Within 24h"

    result["sla_flag"] = result.apply(flag, axis=1) if not result.empty else []
    return result


def excel_bytes(frame: pd.DataFrame, sheet_name: str) -> bytes:
    """Create an in-memory Excel workbook for Streamlit downloads."""
    output = BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        sanitize_export(frame).to_excel(writer, index=False, sheet_name=sheet_name[:31])
    return output.getvalue()


def sanitize_export(frame: pd.DataFrame) -> pd.DataFrame:
    """Escape spreadsheet formula prefixes in text only, never in stored records."""

    def safe_cell(value: Any) -> Any:
        if isinstance(value, str) and (
            value.startswith(("\t", "\r", "\n")) or value.lstrip().startswith(("=", "+", "-", "@"))
        ):
            return "'" + value
        return value

    return frame.map(safe_cell)


def csv_bytes(frame: pd.DataFrame) -> bytes:
    return sanitize_export(frame).to_csv(index=False).encode("utf-8-sig")
