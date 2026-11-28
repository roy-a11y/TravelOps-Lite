"""Regression tests use isolated temporary files, never the project datasets."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

import pandas as pd
import pytest
from openpyxl import load_workbook

from evaluation import (
    BENCHMARK_COLUMNS,
    TEST_COMPLAINT_COLUMNS,
    benchmark_record,
    business_impact_excel_bytes,
    calculate_kpis,
    detect_operational_risks,
    evaluate_classification,
)
from seed_data import build_bookings, build_tickets, seed_sample_data
from utils import (
    BOOKING_COLUMNS,
    TICKET_COLUMNS,
    DataError,
    add_sla_flags,
    append_record,
    csv_bytes,
    excel_bytes,
    file_lock,
    literal_search,
    load_csv,
    mutate_csv,
    parse_timestamp,
    resolution_timestamp,
    sanitize_export,
    save_csv,
    sync_complaint_draft,
    ticket_is_overdue,
    update_record,
    validate_booking,
    write_operations_enabled,
)


@pytest.fixture(autouse=True)
def enable_local_write_mode(monkeypatch):
    """Existing storage tests simulate an explicitly enabled local operator session."""
    monkeypatch.setenv("TRAVELOPS_ALLOW_WRITES", "true")


@pytest.fixture
def booking():
    return build_bookings().iloc[0].to_dict()


@pytest.fixture
def ticket():
    record = build_tickets(build_bookings()).iloc[0].to_dict()
    record.update(ticket_status="Open", created_at="2026-11-25 10:00:00", resolved_at="")
    return record


@pytest.mark.parametrize("query", ["[", "]", "*", "+", "(", ")", ".", "\\"])
def test_literal_search(query):
    frame = pd.DataFrame({"text": [f"value{query}", "plain", None]})
    assert literal_search(frame, query).index.tolist() == [0]


def test_missing_empty_and_malformed_csv(tmp_path):
    path = tmp_path / "bookings.csv"
    assert load_csv(path, BOOKING_COLUMNS).empty
    assert not path.exists()
    path.touch()
    assert load_csv(path, BOOKING_COLUMNS).empty
    path.write_text('booking_id\n"unterminated', encoding="utf-8")
    before = path.read_bytes()
    with pytest.raises(DataError):
        load_csv(path, BOOKING_COLUMNS)
    assert path.read_bytes() == before


def test_public_demo_mode_rejects_persistent_writes(tmp_path, booking, monkeypatch):
    monkeypatch.delenv("TRAVELOPS_ALLOW_WRITES", raising=False)
    assert not write_operations_enabled()
    with pytest.raises(DataError, match="read-only"):
        append_record(tmp_path / "bookings.csv", BOOKING_COLUMNS, booking)
    assert not (tmp_path / "bookings.csv").exists()


def test_public_demo_ui_disables_all_persistent_actions(tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest

    import app

    monkeypatch.delenv("TRAVELOPS_ALLOW_WRITES", raising=False)
    data = tmp_path / "data"
    seed_sample_data(data)
    for variable, filename in [
        ("BOOKINGS_PATH", "bookings.csv"),
        ("TICKETS_PATH", "tickets.csv"),
        ("BENCHMARK_PATH", "benchmark_results.csv"),
        ("TEST_COMPLAINTS_PATH", "test_complaints.csv"),
    ]:
        monkeypatch.setattr(app, variable, data / filename)

    def launch():
        import app

        app.main()

    at = AppTest.from_function(launch).run(timeout=30)

    def widget(elements, label):
        return next(element for element in elements if element.label == label)

    def navigate(page):
        widget(at.radio, "Navigate").set_value(page).run(timeout=30)
        assert not at.exception

    navigate("Booking Management")
    assert widget(at.button, "Save booking").disabled
    assert widget(at.button, "Save status update").disabled
    navigate("Customer Support & Escalations")
    assert widget(at.button, "Save complaint ticket").disabled
    assert widget(at.button, "Save ticket review").disabled
    navigate("Business Impact & Performance")
    assert widget(at.button, "Calculate and save measured benchmark").disabled
    assert widget(at.button, "Save reviewed expected labels").disabled


def test_missing_columns_not_silently_replaced(tmp_path):
    path = tmp_path / "bookings.csv"
    path.write_text("booking_id\nBKG-1\n")
    with pytest.raises(DataError):
        load_csv(path, BOOKING_COLUMNS)
    assert path.read_text() == "booking_id\nBKG-1\n"


@pytest.mark.parametrize(
    "field,value",
    [
        ("booking_amount", -1),
        ("booking_amount", 0),
        ("booking_amount", "bad"),
        ("booking_amount", float("nan")),
        ("booking_amount", float("inf")),
        ("travel_date", "bad"),
        ("travel_date", "2000-01-01"),
        ("booking_status", "Invalid"),
        ("payment_status", "Invalid"),
        ("voucher_status", "Invalid"),
        ("supplier_confirmation", "Invalid"),
        ("service_type", "Invalid"),
        ("booking_id", "bad id"),
        ("customer_name", " "),
    ],
)
def test_booking_validation(booking, field, value):
    booking[field] = value
    assert validate_booking(booking, set())


def test_duplicate_id_and_failed_write(tmp_path, booking):
    path = tmp_path / "bookings.csv"
    append_record(path, BOOKING_COLUMNS, booking)
    original = path.read_bytes()
    duplicate = dict(booking, remarks="another row")
    with pytest.raises(DataError):
        append_record(path, BOOKING_COLUMNS, duplicate)
    with patch("utils.os.replace", side_effect=PermissionError("test failure")):
        with pytest.raises(PermissionError):
            save_csv(pd.DataFrame([dict(booking, remarks="changed")]), path, BOOKING_COLUMNS)
    assert path.read_bytes() == original
    assert not list(tmp_path.glob(".travelops-*.tmp"))


def test_duplicate_ticket_id(tmp_path, ticket):
    path = tmp_path / "tickets.csv"
    append_record(path, TICKET_COLUMNS, ticket)
    with pytest.raises(DataError):
        append_record(path, TICKET_COLUMNS, dict(ticket, complaint_text="Another complaint"))
    assert len(load_csv(path, TICKET_COLUMNS)) == 1


def test_serialization_failure_preserves_file(tmp_path, booking):
    path = tmp_path / "bookings.csv"
    frame = pd.DataFrame([booking])
    save_csv(frame, path, BOOKING_COLUMNS)
    original = path.read_bytes()
    with patch.object(pd.DataFrame, "to_csv", side_effect=OSError("disk full")):
        with pytest.raises(OSError):
            save_csv(frame, path, BOOKING_COLUMNS)
    assert path.read_bytes() == original
    assert not list(tmp_path.glob(".travelops-*.tmp"))


def increment_file(path):
    def change(frame):
        frame.loc[0, "count"] = int(frame.loc[0, "count"]) + 1
        return frame

    mutate_csv(Path(path), ["count"], change)


def test_concurrent_updates_and_lock_timeout(tmp_path):
    path = tmp_path / "counter.csv"
    save_csv(pd.DataFrame({"count": [0]}), path, ["count"])
    with ThreadPoolExecutor(max_workers=3) as executor:
        list(executor.map(increment_file, [str(path)] * 12))
    assert int(load_csv(path, ["count"]).iloc[0, 0]) == 12
    with file_lock(path):
        with pytest.raises(DataError):
            with file_lock(path, timeout=0.05):
                pytest.fail("second lock must not acquire")


def test_stale_update_and_unknown_id(tmp_path, booking):
    path = tmp_path / "bookings.csv"
    append_record(path, BOOKING_COLUMNS, booking)
    original = load_csv(path, BOOKING_COLUMNS).iloc[0].to_dict()
    update_record(
        path,
        BOOKING_COLUMNS,
        "booking_id",
        booking["booking_id"],
        {"remarks": "first edit"},
        original,
    )
    with pytest.raises(DataError):
        update_record(
            path,
            BOOKING_COLUMNS,
            "booking_id",
            booking["booking_id"],
            {"remarks": "stale edit"},
            original,
        )
    with pytest.raises(DataError):
        update_record(path, BOOKING_COLUMNS, "booking_id", "MISSING", {}, {})
    assert load_csv(path, BOOKING_COLUMNS).iloc[0]["remarks"] == "first edit"


@pytest.mark.parametrize(
    "text", ["=1+1", "+SUM(A1)", "-SUM(A1)", "@SUM(A1)", "\t=1", "\r=1", "  =1"]
)
def test_safe_exports(text):
    frame = pd.DataFrame({"text": [text], "amount": [-25.5]})
    safe = sanitize_export(frame)
    assert safe.iloc[0]["text"].startswith("'")
    assert safe.iloc[0]["amount"] == -25.5
    assert frame.iloc[0]["text"] == text
    assert "'" in csv_bytes(frame).decode("utf-8-sig")
    workbook = load_workbook(BytesIO(excel_bytes(frame, "Test")))
    assert workbook.active["A2"].data_type == "s"
    assert workbook.active["B2"].value == -25.5


def test_draft_reset_and_operator_edits():
    state = {}
    sync_complaint_draft(state, "B1", "Customer One", "voucher missing")
    state["draft_response"] = "Operator edit"
    sync_complaint_draft(state, "B1", "Customer One", "voucher missing")
    assert state["draft_response"] == "Operator edit"
    sync_complaint_draft(state, "B2", "Customer Two", "refund requested")
    assert "Customer Two" in state["draft_response"]
    assert state["draft_category"] == "Refund Request"


def test_resolution_lifecycle(tmp_path, ticket):
    path = tmp_path / "tickets.csv"
    append_record(path, TICKET_COLUMNS, ticket)

    def transition(status, timestamp):
        original = load_csv(path, TICKET_COLUMNS).iloc[0].to_dict()
        update_record(
            path,
            TICKET_COLUMNS,
            "ticket_id",
            ticket["ticket_id"],
            {"ticket_status": status, "updated_at": timestamp},
            original,
        )
        return load_csv(path, TICKET_COLUMNS).iloc[0]["resolved_at"]

    assert transition("Resolved", "2026-11-26 09:00:00") == "2026-11-26 09:00:00"
    assert transition("Resolved", "2026-11-26 10:00:00") == "2026-11-26 09:00:00"
    assert transition("Open", "2026-11-26 11:00:00") == ""
    assert transition("Resolved", "2026-11-27 10:00:00") == "2026-11-27 10:00:00"
    assert (
        resolution_timestamp({"ticket_status": "Resolved", "resolved_at": ""}, "Resolved", "now")
        == ""
    )


def test_sla_and_metrics(ticket):
    at_deadline = datetime(2026, 11, 26, 10)
    assert not ticket_is_overdue(ticket, at_deadline)
    assert ticket_is_overdue(ticket, datetime(2026, 11, 26, 10, 0, 1))
    assert parse_timestamp("2026-11-25T04:30:00Z") == parse_timestamp(ticket["created_at"])
    unknown = dict(ticket, created_at="bad")
    assert not ticket_is_overdue(unknown)
    assert add_sla_flags(pd.DataFrame([unknown])).iloc[0]["sla_flag"] == "Unknown timestamp"
    resolved = dict(ticket, ticket_status="Resolved", resolved_at="2026-11-26 12:00:00")
    invalid = dict(resolved, resolved_at="2026-11-24")
    legacy = dict(resolved, resolved_at="")
    rows = pd.DataFrame([resolved, invalid, legacy, ticket])
    kpis = calculate_kpis(pd.DataFrame(), rows, datetime(2026, 11, 27)).set_index("metric")
    assert kpis.loc["Average resolution time", "value"] == 26
    assert kpis.loc["SLA compliance rate", "value"] == 0
    assert kpis.loc["Overdue ticket count", "value"] == 1
    assert pd.isna(kpis.loc["Booking confirmation rate", "value"])


def test_risk_priority_and_open_complaints(booking, ticket):
    booking.update(
        travel_date="2026-11-27",
        booking_status="Escalated",
        voucher_status="Pending",
        payment_status="Paid",
        supplier_confirmation="Awaiting",
    )
    ticket.update(booking_id=booking["booking_id"])
    risks = detect_operational_risks(
        pd.DataFrame([booking]), pd.DataFrame([ticket]), datetime(2026, 11, 27)
    )
    assert risks["risk_level"].tolist() == ["Critical", "High", "High", "SLA breached"]
    booking.update(
        booking_status="Confirmed", voucher_status="Issued", supplier_confirmation="Confirmed"
    )
    ticket["created_at"] = "2026-11-26 23:00:00"
    risks = detect_operational_risks(
        pd.DataFrame([booking]), pd.DataFrame([ticket]), datetime(2026, 11, 27)
    )
    assert risks["risk_level"].tolist() == ["Open complaint"]


def test_benchmark_and_empty_evaluation():
    result = benchmark_record("Measured task", [10, 12, 8], [5, 6, 4])
    assert result["time_saved_minutes"] == 5
    assert result["time_reduction_percent"] == 50
    slower = benchmark_record("Measured task", [1, 1, 1], [2, 2, 2])
    assert slower["time_reduction_percent"] == -100
    for invalid in ([], [1, 2], [0, 1, 2], [float("nan"), 1, 2]):
        with pytest.raises(DataError):
            benchmark_record("Task", invalid, [1, 2, 3])
    evaluation = evaluate_classification(pd.DataFrame(columns=TEST_COMPLAINT_COLUMNS))
    assert evaluation[evaluation["classification_result"] == "Incorrect"].empty
    workbook = load_workbook(
        BytesIO(
            business_impact_excel_bytes(
                calculate_kpis(pd.DataFrame(), pd.DataFrame()),
                pd.DataFrame(),
                pd.DataFrame(columns=BENCHMARK_COLUMNS),
                evaluation,
            )
        )
    )
    assert len(workbook.sheetnames) == 4


def test_migration_preserves_historical_data(tmp_path, ticket):
    directory = tmp_path / "data"
    directory.mkdir()
    path = directory / "tickets.csv"
    legacy = pd.DataFrame([ticket]).drop(columns="resolved_at")
    legacy.to_csv(path, index=False)
    original = path.read_bytes()
    migrated = load_csv(path, TICKET_COLUMNS)
    assert migrated.iloc[0]["resolved_at"] == ""
    pd.testing.assert_frame_equal(migrated.drop(columns="resolved_at"), legacy.astype(str))
    backups = list((tmp_path / "backups").glob("*.csv"))
    assert len(backups) == 1
    assert backups[0].read_bytes() == original
    load_csv(path, TICKET_COLUMNS)
    assert len(list((tmp_path / "backups").glob("*.csv"))) == 1


def test_seed_reproducibility_and_overwrite_protection(tmp_path):
    data = tmp_path / "data"
    seed_sample_data(data)
    original = (data / "bookings.csv").read_bytes()
    with pytest.raises(DataError):
        seed_sample_data(data)
    assert (data / "bookings.csv").read_bytes() == original
    seed_sample_data(data, reset=True)
    assert len(list((tmp_path / "backups").glob("*.csv"))) == 2
    bookings, tickets = build_bookings(), build_tickets(build_bookings())
    pd.testing.assert_frame_equal(tickets, build_tickets(bookings))
    assert set(tickets.booking_id) <= set(bookings.booking_id)
    for _, ticket in tickets[tickets.ticket_status == "Resolved"].iterrows():
        assert parse_timestamp(ticket.created_at) < parse_timestamp(ticket.resolved_at)


def test_ui_pages_and_forms(tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest

    import app

    data = tmp_path / "data"
    seed_sample_data(data)
    for variable, filename in [
        ("BOOKINGS_PATH", "bookings.csv"),
        ("TICKETS_PATH", "tickets.csv"),
        ("BENCHMARK_PATH", "benchmark_results.csv"),
        ("TEST_COMPLAINTS_PATH", "test_complaints.csv"),
    ]:
        monkeypatch.setattr(app, variable, data / filename)

    def launch():
        import app

        app.main()

    at = AppTest.from_function(launch).run(timeout=30)
    assert not at.exception
    assert at.metric[0].value == "50"

    def widget(elements, label):
        return next(element for element in elements if element.label == label)

    def navigate(page):
        widget(at.radio, "Navigate").set_value(page).run(timeout=30)
        assert not at.exception
        assert not at.error

    navigate("Booking Management")
    widget(at.text_input, "Search bookings").set_value("[").run()
    assert not at.exception
    assert at.dataframe[0].value.empty
    widget(at.text_input, "Search bookings").set_value("").run()
    for label, value in [
        ("Customer name", "Test Customer"),
        ("Travel agent", "Test Agent"),
        ("Supplier name", "Test Supplier"),
        ("Destination", "Goa"),
    ]:
        widget(at.text_input, label).set_value(value)
    widget(at.number_input, "Booking amount (INR)").set_value(5000)
    widget(at.button, "Save booking").click().run()
    assert not at.exception
    assert not at.error
    assert len(load_csv(data / "bookings.csv", BOOKING_COLUMNS)) == 51
    widget(at.selectbox, "Select booking to update").select("BKG-1051").run()
    widget(at.button, "Save status update").click().run()
    assert not at.exception
    assert not at.error
    navigate("Customer Support & Escalations")
    widget(at.selectbox, "Booking associated with complaint").select("BKG-1051").run()
    widget(at.text_area, "Customer complaint").set_value("My voucher is missing").run()
    widget(at.button, "Analyze with rules").click().run()
    assert at.session_state["draft_category"] == "Voucher Delay"
    assert "Test Customer" in at.session_state["draft_response"]
    widget(at.text_area, "Professional response draft (not sent)").set_value("Operator note").run()
    widget(at.selectbox, "Booking associated with complaint").select("BKG-1001").run()
    assert at.session_state["support_complaint"] == ""
    assert "Vihaan Rao" in at.session_state["draft_response"]
    widget(at.selectbox, "Booking associated with complaint").select("BKG-1051").run()
    widget(at.text_area, "Customer complaint").set_value("My voucher is missing").run()
    widget(at.button, "Analyze with rules").click().run()
    widget(at.button, "Save complaint ticket").click().run()
    assert not at.exception
    assert not at.error
    saved = load_csv(data / "tickets.csv", TICKET_COLUMNS)
    assert len(saved) == 16
    widget(at.selectbox, "Ticket").select(saved.iloc[-1].ticket_id).run()
    [element for element in at.selectbox if element.label == "Ticket status"][-1].select("Resolved")
    widget(at.button, "Save ticket review").click().run()
    assert not at.exception
    assert not at.error
    assert load_csv(data / "tickets.csv", TICKET_COLUMNS).iloc[-1].resolved_at
    navigate("Reports")
    for report in [
        "Booking Status Report",
        "Pending Supplier Confirmations",
        "Pending Vouchers",
        "Unresolved Customer Complaints",
    ]:
        widget(at.selectbox, "Report").select(report).run()
        assert not at.exception
    navigate("Business Impact & Performance")
    widget(at.text_input, "Filter by booking ID or issue").set_value("(").run()
    assert not at.exception
    widget(at.radio, "Show").set_value("Incorrect").run()
    assert not at.exception
    # Test-only measurements stay entirely in the temporary fixture directory.
    widget(at.text_input, "Task measured").set_value("Automated test fixture only")
    for label in ["Manual trial 1", "Manual trial 2", "Manual trial 3"]:
        widget(at.number_input, label).set_value(10.0)
    for label in [
        "Software-assisted trial 1",
        "Software-assisted trial 2",
        "Software-assisted trial 3",
    ]:
        widget(at.number_input, label).set_value(5.0)
    widget(at.button, "Calculate and save measured benchmark").click().run()
    assert not at.exception
    assert not at.error
    measured = load_csv(data / "benchmark_results.csv", BENCHMARK_COLUMNS)
    assert float(measured.iloc[0].time_reduction_percent) == 50
    widget(at.button, "Calculate and save measured benchmark").click().run()
    assert len(load_csv(data / "benchmark_results.csv", BENCHMARK_COLUMNS)) == 1
    # Empty datasets must still render every page (including the evaluation filters).
    save_csv(pd.DataFrame(columns=BOOKING_COLUMNS), data / "bookings.csv", BOOKING_COLUMNS)
    save_csv(pd.DataFrame(columns=TICKET_COLUMNS), data / "tickets.csv", TICKET_COLUMNS)
    for page in [
        "Dashboard",
        "Booking Management",
        "Customer Support & Escalations",
        "Reports",
        "Business Impact & Performance",
    ]:
        navigate(page)
