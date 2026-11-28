"""Business-impact calculations for the TravelOps Lite synthetic demonstration."""

from __future__ import annotations

import math
from datetime import datetime, timedelta
from io import BytesIO

import pandas as pd

from utils import (
    BOOKING_COLUMNS,
    TICKET_COLUMNS,
    DataError,
    classify_complaint,
    local_now,
    parse_timestamp,
    sanitize_export,
    ticket_is_overdue,
)

BENCHMARK_COLUMNS = [
    "recorded_at",
    "task_name",
    "manual_trial_1_minutes",
    "manual_trial_2_minutes",
    "manual_trial_3_minutes",
    "software_trial_1_minutes",
    "software_trial_2_minutes",
    "software_trial_3_minutes",
    "average_manual_minutes",
    "average_software_minutes",
    "time_saved_minutes",
    "time_reduction_percent",
]
TEST_COMPLAINT_COLUMNS = [
    "complaint_id",
    "complaint_text",
    "expected_category",
    "expected_priority",
]


def detect_operational_risks(
    bookings: pd.DataFrame, tickets: pd.DataFrame, now: datetime | None = None
) -> pd.DataFrame:
    """Return demonstration risks. Date-only travel dates use a conservative calendar-day proxy."""
    now = parse_timestamp(now) if now is not None else local_now()
    today = now.date()
    tomorrow = today + timedelta(days=1)
    risks: list[dict[str, str]] = []
    booking_risk_ids: set[str] = set()

    for _, booking in bookings.iterrows():
        booking_id = str(booking.get("booking_id", ""))
        travel_date = parse_timestamp(booking.get("travel_date"))
        # CSV dates have no time. Treat today and tomorrow as a conservative "within 24h" calendar window.
        travel_is_soon = pd.notna(travel_date) and today <= travel_date.date() <= tomorrow
        if travel_is_soon and booking.get("voucher_status") == "Pending":
            risks.append(
                {
                    "booking_id": booking_id,
                    "detected_issue": "Travel date is within the next calendar day and voucher is pending.",
                    "risk_level": "Critical",
                    "recommended_action": "Prioritise voucher issuance and confirm delivery with the customer.",
                }
            )
            booking_risk_ids.add(booking_id)
        if (
            booking.get("payment_status") == "Paid"
            and booking.get("supplier_confirmation") == "Awaiting"
        ):
            risks.append(
                {
                    "booking_id": booking_id,
                    "detected_issue": "Payment is completed but supplier confirmation is still awaiting.",
                    "risk_level": "High",
                    "recommended_action": "Contact the supplier, set a follow-up deadline, and update the booking.",
                }
            )
            booking_risk_ids.add(booking_id)
        if booking.get("booking_status") == "Escalated":
            risks.append(
                {
                    "booking_id": booking_id,
                    "detected_issue": "Booking status is escalated.",
                    "risk_level": "High",
                    "recommended_action": "Review the escalation owner, next action, and customer impact immediately.",
                }
            )
            booking_risk_ids.add(booking_id)

    for _, ticket in tickets.iterrows():
        booking_id = str(ticket.get("booking_id", ""))
        if ticket.get("ticket_status") != "Resolved":
            booking_risk_ids.add(booking_id)
        if ticket_is_overdue(ticket, now):
            booking_id = str(ticket.get("booking_id", ""))
            risks.append(
                {
                    "booking_id": booking_id,
                    "detected_issue": f"Unresolved complaint {ticket.get('ticket_id', '')} is older than the 24-hour demonstration SLA.",
                    "risk_level": "SLA breached",
                    "recommended_action": "Assign an owner, update the customer, and record the next follow-up.",
                }
            )
            booking_risk_ids.add(booking_id)
        elif ticket.get("ticket_status") != "Resolved":
            risks.append(
                {
                    "booking_id": booking_id,
                    "detected_issue": "Unresolved complaint requires follow-up.",
                    "risk_level": "Open complaint",
                    "recommended_action": "Review the complaint and verify its creation timestamp and next action.",
                }
            )

    for _, booking in bookings.iterrows():
        booking_id = str(booking.get("booking_id", ""))
        complete = (
            booking.get("booking_status") == "Confirmed"
            and booking.get("payment_status") == "Paid"
            and booking.get("voucher_status") == "Issued"
            and booking.get("supplier_confirmation") == "Confirmed"
        )
        if complete and booking_id not in booking_risk_ids:
            risks.append(
                {
                    "booking_id": booking_id,
                    "detected_issue": "Confirmed booking has no outstanding booking requirements.",
                    "risk_level": "Normal",
                    "recommended_action": "Continue normal monitoring until travel is completed.",
                }
            )
        elif not complete and booking_id not in booking_risk_ids:
            risks.append(
                {
                    "booking_id": booking_id,
                    "detected_issue": "Booking has outstanding requirements.",
                    "risk_level": "Needs review",
                    "recommended_action": "Review payment, voucher, booking and supplier statuses.",
                }
            )
    frame = pd.DataFrame(
        risks, columns=["booking_id", "detected_issue", "risk_level", "recommended_action"]
    )
    # Keep every issue visible, but present the highest operational priority first.
    order = {
        "Critical": 0,
        "High": 1,
        "SLA breached": 2,
        "Open complaint": 3,
        "Needs review": 4,
        "Normal": 5,
    }
    return (
        frame.assign(priority_order=frame["risk_level"].map(order))
        .sort_values(["priority_order", "booking_id"], kind="stable")
        .drop(columns="priority_order")
        .reset_index(drop=True)
    )


def calculate_kpis(
    bookings: pd.DataFrame, tickets: pd.DataFrame, now: datetime | None = None
) -> pd.DataFrame:
    """Calculate KPI values and show their exact denominator/eligibility assumption."""
    bookings = bookings.reindex(columns=BOOKING_COLUMNS, fill_value="")
    tickets = tickets.reindex(columns=TICKET_COLUMNS, fill_value="")
    reference = parse_timestamp(now) if now is not None else local_now()
    total_bookings = len(bookings)
    confirmed = int((bookings["booking_status"] == "Confirmed").sum()) if total_bookings else 0
    pending_vouchers = int((bookings["voucher_status"] == "Pending").sum()) if total_bookings else 0
    supplier_confirmed = (
        int((bookings["supplier_confirmation"] == "Confirmed").sum()) if total_bookings else 0
    )
    total_tickets = len(tickets)
    open_tickets = int((tickets["ticket_status"] != "Resolved").sum()) if total_tickets else 0
    overdue_tickets = (
        int(tickets.apply(lambda row: ticket_is_overdue(row, reference), axis=1).sum())
        if total_tickets
        else 0
    )

    resolved = (
        tickets[tickets["ticket_status"] == "Resolved"].copy() if total_tickets else pd.DataFrame()
    )
    if not resolved.empty:

        def duration(row: pd.Series) -> float:
            created = parse_timestamp(row["created_at"])
            finished = parse_timestamp(row["resolved_at"])
            if pd.isna(created) or pd.isna(finished) or not created <= finished <= reference:
                return float("nan")
            return (finished - created).total_seconds() / 3600

        resolved["resolution_hours"] = resolved.apply(duration, axis=1)
        eligible = resolved[
            resolved["resolution_hours"].notna() & (resolved["resolution_hours"] >= 0)
        ]
    else:
        eligible = pd.DataFrame(columns=["resolution_hours"])
    eligible_count = len(eligible)
    average_resolution = float(eligible["resolution_hours"].mean()) if eligible_count else None
    sla_compliant = int((eligible["resolution_hours"] <= 24).sum()) if eligible_count else 0

    def percentage(numerator: int, denominator: int) -> float | None:
        return round(numerator / denominator * 100, 1) if denominator else None

    return pd.DataFrame(
        [
            {
                "metric": "Booking confirmation rate",
                "value": percentage(confirmed, total_bookings),
                "unit": "%",
                "denominator": f"Confirmed bookings ({confirmed}) / all bookings ({total_bookings})",
            },
            {
                "metric": "Pending voucher rate",
                "value": percentage(pending_vouchers, total_bookings),
                "unit": "%",
                "denominator": f"Bookings with pending voucher ({pending_vouchers}) / all bookings ({total_bookings})",
            },
            {
                "metric": "Supplier confirmation rate",
                "value": percentage(supplier_confirmed, total_bookings),
                "unit": "%",
                "denominator": f"Supplier-confirmed bookings ({supplier_confirmed}) / all bookings ({total_bookings})",
            },
            {
                "metric": "Open ticket count",
                "value": open_tickets,
                "unit": "count",
                "denominator": f"Unresolved tickets / all tickets ({total_tickets}); this is a count, not a rate",
            },
            {
                "metric": "Overdue ticket count",
                "value": overdue_tickets,
                "unit": "count",
                "denominator": f"Unresolved tickets older than 24 hours / unresolved tickets ({open_tickets}); this is a count, not a rate",
            },
            {
                "metric": "Average resolution time",
                "value": round(average_resolution, 1) if average_resolution is not None else None,
                "unit": "hours",
                "denominator": f"Total resolution hours / resolved tickets with valid created_at and resolved_at ({eligible_count}); excludes unknown, future or reversed times",
            },
            {
                "metric": "SLA compliance rate",
                "value": percentage(sla_compliant, eligible_count),
                "unit": "%",
                "denominator": f"Resolved tickets within 24 hours ({sla_compliant}) / eligible resolved tickets ({eligible_count})",
            },
        ]
    )


def evaluate_classification(test_complaints: pd.DataFrame) -> pd.DataFrame:
    """Evaluate category predictions against manually reviewable synthetic expected labels."""
    rows: list[dict[str, object]] = []
    for _, complaint in test_complaints.iterrows():
        prediction = classify_complaint(
            str(complaint.get("complaint_text", "")), "Evaluation Customer"
        )
        expected_category = str(complaint.get("expected_category", ""))
        rows.append(
            {
                "complaint_id": complaint.get("complaint_id", ""),
                "complaint_text": complaint.get("complaint_text", ""),
                "expected_category": expected_category,
                "predicted_category": prediction["category"],
                "expected_priority": complaint.get("expected_priority", ""),
                "predicted_priority": prediction["priority"],
                "classification_result": "Correct"
                if prediction["category"] == expected_category
                else "Incorrect",
            }
        )
    return pd.DataFrame(
        rows,
        columns=[
            "complaint_id",
            "complaint_text",
            "expected_category",
            "predicted_category",
            "expected_priority",
            "predicted_priority",
            "classification_result",
        ],
    )


def benchmark_record(
    task_name: str, manual_times: list[float], software_times: list[float]
) -> dict[str, object]:
    """Build a record from operator-entered timings only; this function never invents measurements."""
    if not task_name.strip() or len(task_name) > 500:
        raise DataError("Enter a task name of 1-500 characters.")
    if len(manual_times) != 3 or len(software_times) != 3:
        raise DataError("Exactly three trials per method are required.")
    if any(
        not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0
        for value in manual_times + software_times
    ):
        raise DataError("All six measured timings must be finite and greater than zero.")
    average_manual = sum(manual_times) / len(manual_times)
    average_software = sum(software_times) / len(software_times)
    saved = average_manual - average_software
    reduction = (saved / average_manual * 100) if average_manual else 0
    return {
        "recorded_at": datetime.now().replace(microsecond=0).isoformat(sep=" "),
        "task_name": task_name.strip(),
        "manual_trial_1_minutes": manual_times[0],
        "manual_trial_2_minutes": manual_times[1],
        "manual_trial_3_minutes": manual_times[2],
        "software_trial_1_minutes": software_times[0],
        "software_trial_2_minutes": software_times[1],
        "software_trial_3_minutes": software_times[2],
        "average_manual_minutes": round(average_manual, 2),
        "average_software_minutes": round(average_software, 2),
        "time_saved_minutes": round(saved, 2),
        "time_reduction_percent": round(reduction, 1),
    }


def business_impact_excel_bytes(
    kpis: pd.DataFrame, risks: pd.DataFrame, benchmarks: pd.DataFrame, evaluation: pd.DataFrame
) -> bytes:
    """Build the requested multi-sheet Business Impact workbook in memory."""
    output = BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        sanitize_export(kpis).to_excel(writer, index=False, sheet_name="Operational KPIs")
        sanitize_export(risks).to_excel(writer, index=False, sheet_name="Risk Assessment")
        sanitize_export(benchmarks).to_excel(writer, index=False, sheet_name="Benchmark Results")
        sanitize_export(evaluation).to_excel(
            writer, index=False, sheet_name="Classification Evaluation"
        )
    return output.getvalue()
