# API reference

This reference covers every module-level function in the application. They are internal application APIs, not public HTTP endpoints. `DataError` is a `ValueError` subclass used for safe storage/validation feedback.

## `utils`

| Signature | Returns | Raises / notes |
| --- | --- | --- |
| `write_operations_enabled() -> bool` | Whether persistent writes are enabled. | True only for `TRAVELOPS_ALLOW_WRITES` values `1`, `true`, or `yes` (case-insensitive). |
| `require_write_operations() -> None` | None. | `DataError` if public read-only mode is active. |
| `file_lock(path: Path, timeout: float = 5.0) -> Iterator[None]` | Context manager holding a sidecar lock. | `DataError` on timeout; may propagate OS file errors. |
| `backup_csv(path: Path) -> Path` | Timestamped backup path. | May propagate file errors. |
| `_atomic_write(frame: pd.DataFrame, path: Path) -> None` | None. | Internal helper; may propagate serialization or OS errors. |
| `validate_frame(frame: pd.DataFrame, columns: list[str]) -> None` | None. | `DataError` for schema, ID, enum, numeric, or booking-data violations. |
| `load_csv(path: Path, columns: list[str]) -> pd.DataFrame` | Validated frame; missing/zero-byte file becomes an empty frame. | `DataError` for unreadable/corrupt content or validation errors; may migrate missing `resolved_at`. |
| `save_csv(frame: pd.DataFrame, path: Path, columns: list[str]) -> None` | None. | `DataError` for read-only mode or invalid data; may propagate write errors. |
| `mutate_csv(path: Path, columns: list[str], change: Callable[[pd.DataFrame], pd.DataFrame]) -> None` | None. | Runs read, change, validation, and atomic replace under one lock; propagates `DataError`/write errors. |
| `append_record(path: Path, columns: list[str], record: dict[str, Any]) -> None` | None. | Rejects replayed records and values over 5,000 characters with `DataError`. |
| `update_record(path: Path, columns: list[str], identifier: str, record_id: str, changes: dict[str, Any], expected: dict[str, Any]) -> None` | None. | Rejects absent/stale records, long fields, or invalid resolution transitions with `DataError`. |
| `resolution_timestamp(ticket: Any, status: str, now: str) -> str` | New, preserved, or cleared `resolved_at` value. | Reopening clears it; an already resolved ticket preserves its existing value. |
| `literal_search(frame: pd.DataFrame, query: str) -> pd.DataFrame` | Filtered copy. | Uses literal, case-insensitive matching with `regex=False`; no regex exception for special characters. |
| `sync_complaint_draft(state: MutableMapping, booking_id: str, customer: str, text: str) -> None` | None. | Replaces draft fields only when booking, customer, or text context changes. |
| `next_id(frame: pd.DataFrame, prefix: str) -> str` | Readable next ID, e.g. `BKG-1001`. | Uses the first frame column as the ID source. |
| `validate_booking(record: dict[str, Any], existing_ids: set[str]) -> list[str]` | User-facing validation messages; empty means valid. | Does not raise for ordinary form mistakes. |
| `classify_complaint(text: str, customer_name: str) -> dict[str, str]` | `category`, `priority`, `action`, and `response`. | Keyword rules only; does not transmit a message or approve a refund. |
| `parse_timestamp(value: Any) -> pd.Timestamp` | Asia/Kolkata timestamp or `pd.NaT`. | Invalid values return `pd.NaT`. |
| `local_now() -> pd.Timestamp` | Current Asia/Kolkata time. | None. |
| `ticket_is_overdue(ticket: pd.Series, now: datetime | None = None) -> bool` | Whether a non-resolved ticket is strictly older than 24 hours. | Invalid creation time is not overdue. |
| `add_sla_flags(tickets: pd.DataFrame) -> pd.DataFrame` | Copy with `sla_flag`. | Flags are `Resolved`, `Overdue`, `Within 24h`, or `Unknown timestamp`. |
| `excel_bytes(frame: pd.DataFrame, sheet_name: str) -> bytes` | Sanitized one-sheet XLSX bytes. | May propagate OpenPyXL/write errors. |
| `sanitize_export(frame: pd.DataFrame) -> pd.DataFrame` | Copy with formula-like text escaped. | Keeps numeric cells numeric and stored data unchanged. |
| `csv_bytes(frame: pd.DataFrame) -> bytes` | UTF-8-SIG sanitized CSV bytes. | None. |

## `evaluation`

| Signature | Returns | Raises / notes |
| --- | --- | --- |
| `detect_operational_risks(bookings: pd.DataFrame, tickets: pd.DataFrame, now: datetime | None = None) -> pd.DataFrame` | Risk rows: booking ID, issue, risk level, recommended action. | Uses today/tomorrow as a conservative date-only voucher window. |
| `calculate_kpis(bookings: pd.DataFrame, tickets: pd.DataFrame, now: datetime | None = None) -> pd.DataFrame` | Seven KPI rows with `metric`, `value`, `unit`, and `denominator`. | Missing eligible denominators yield null/`N/A` values at the UI. |
| `evaluate_classification(test_complaints: pd.DataFrame) -> pd.DataFrame` | Expected/predicted category and priority plus result. | Compares category only; empty input returns the declared output columns. |
| `benchmark_record(task_name: str, manual_times: list[float], software_times: list[float]) -> dict[str, object]` | One benchmark CSV record. | `DataError` unless task name is 1-500 characters and exactly three finite positive values are supplied per method. |
| `business_impact_excel_bytes(kpis: pd.DataFrame, risks: pd.DataFrame, benchmarks: pd.DataFrame, evaluation: pd.DataFrame) -> bytes` | Four-sheet XLSX report bytes. | May propagate OpenPyXL/write errors. |

## `seed_data`

| Signature | Returns | Raises / notes |
| --- | --- | --- |
| `build_bookings() -> pd.DataFrame` | 50 reproducible fictional booking rows. | Uses `RANDOM_SEED = 20261127`. |
| `build_tickets(bookings: pd.DataFrame) -> pd.DataFrame` | 15 reproducible fictional ticket rows linked to input booking IDs. | Resolved generated rows have non-negative durations. |
| `seed_sample_data(data_dir: Path = DATA_DIR, reset: bool = False) -> None` | None. | `DataError` if booking/ticket files exist without explicit reset; reset backs up existing files first. |

## `app`

All of these presentation functions return `None`; they render Streamlit widgets or coordinate page-level operations.

| Signature | Responsibility | Errors |
| --- | --- | --- |
| `save_notice(message: str) -> None` | Stores a success notice in Streamlit session state. | None. |
| `option_index(options: list[str], value: object) -> int` | Finds a safe select-box index. | Falls back to `0`. |
| `display_bookings(frame: pd.DataFrame) -> None` | Renders bookings with INR display formatting. | None. |
| `dashboard(bookings: pd.DataFrame, tickets: pd.DataFrame) -> None` | Renders metrics, Plotly charts, and recent records. | None. |
| `booking_management(bookings: pd.DataFrame) -> None` | Renders search/filter/add/update booking UI. | Storage errors reach `main`. |
| `render_add_booking(bookings: pd.DataFrame) -> None` | Validates and persists a new booking when permitted. | `DataError` from storage reaches `main`. |
| `render_update_booking(bookings: pd.DataFrame) -> None` | Renders and persists a selected booking update. | `DataError` from stale/invalid storage operations reaches `main`. |
| `support_and_escalations(bookings: pd.DataFrame, tickets: pd.DataFrame) -> None` | Renders rule suggestions and ticket creation. | `DataError` reaches `main`. |
| `render_existing_tickets(tickets: pd.DataFrame) -> None` | Renders SLA queue and ticket review form. | `DataError` reaches `main`. |
| `business_impact(bookings: pd.DataFrame, tickets: pd.DataFrame, benchmark_results: pd.DataFrame, test_complaints: pd.DataFrame) -> None` | Renders KPI, risk, benchmark, and evaluation tabs. | None beyond delegated operations. |
| `render_benchmark(benchmark_results: pd.DataFrame) -> None` | Renders three-trial measurement UI. | `DataError` reaches `main` after a storage operation. |
| `render_classification_evaluation(test_complaints: pd.DataFrame) -> None` | Renders expected-label review and result table. | `DataError` reaches `main` when saving labels. |
| `render_impact_report(kpis: pd.DataFrame, risks: pd.DataFrame, benchmark_results: pd.DataFrame, test_complaints: pd.DataFrame) -> None` | Renders Excel report download. | May surface workbook-generation errors. |
| `reports(bookings: pd.DataFrame, tickets: pd.DataFrame) -> None` | Renders standard report previews and downloads. | May surface export errors. |
| `save_reviewed_labels(reviewed: pd.DataFrame, expected: pd.DataFrame) -> None` | Saves label edits with a stale-data check. | `DataError` when source labels changed. |
| `main() -> None` | Configures Streamlit, navigation, and safe error boundary. | Catches `DataError`, `OSError`, `ValueError`, `TypeError` for user-facing display. |
| `render_page(page: str) -> None` | Loads all datasets and invokes the selected page. | Loading errors propagate to `main`. |
