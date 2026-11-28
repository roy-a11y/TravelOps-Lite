"""TravelOps Lite - Travel Booking & Escalation Management System."""

from __future__ import annotations

import logging
from datetime import date
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

from evaluation import (
    BENCHMARK_COLUMNS,
    TEST_COMPLAINT_COLUMNS,
    benchmark_record,
    business_impact_excel_bytes,
    calculate_kpis,
    detect_operational_risks,
    evaluate_classification,
)
from utils import (
    BOOKING_COLUMNS,
    BOOKING_STATUSES,
    CATEGORIES,
    PAYMENT_STATUSES,
    PRIORITIES,
    SERVICE_TYPES,
    SUPPLIER_STATUSES,
    TICKET_COLUMNS,
    TICKET_STATUSES,
    VOUCHER_STATUSES,
    DataError,
    add_sla_flags,
    append_record,
    classify_complaint,
    csv_bytes,
    excel_bytes,
    literal_search,
    load_csv,
    local_now,
    mutate_csv,
    next_id,
    sync_complaint_draft,
    update_record,
    validate_booking,
    write_operations_enabled,
)

ROOT = Path(__file__).parent
DATA_DIR = ROOT / "data"
BOOKINGS_PATH = DATA_DIR / "bookings.csv"
TICKETS_PATH = DATA_DIR / "tickets.csv"
BENCHMARK_PATH = DATA_DIR / "benchmark_results.csv"
TEST_COMPLAINTS_PATH = DATA_DIR / "test_complaints.csv"


def save_notice(message: str) -> None:
    """Keep a successful-save confirmation visible after Streamlit reruns."""
    st.session_state["save_notice"] = message


def option_index(options: list[str], value: object) -> int:
    """Safely select a persisted CSV value in a Streamlit select box."""
    return options.index(str(value)) if str(value) in options else 0


def display_bookings(frame: pd.DataFrame) -> None:
    """Show bookings with INR formatting while preserving the original data frame."""
    shown = frame.copy()
    if "booking_amount" in shown:
        shown["booking_amount"] = pd.to_numeric(shown["booking_amount"], errors="coerce").map(
            lambda amount: f"INR {amount:,.0f}" if pd.notna(amount) else "-"
        )
    st.dataframe(shown, width="stretch", hide_index=True, height=360)


def dashboard(bookings: pd.DataFrame, tickets: pd.DataFrame) -> None:
    st.title("Travel Operations Dashboard")
    st.caption(
        "Synthetic-data demonstration - all customer, supplier, booking, and complaint records are fictional."
    )

    booking_status = (
        bookings["booking_status"].astype(str) if not bookings.empty else pd.Series(dtype=str)
    )
    pending_supplier = (bookings["supplier_confirmation"] == "Awaiting").sum()
    pending_hotel_vouchers = (
        (bookings["service_type"] == "Hotel") & (bookings["voucher_status"] == "Pending")
    ).sum()
    first_row = st.columns(4)
    first_row[0].metric("Total bookings", len(bookings))
    first_row[1].metric("Confirmed", int((booking_status == "Confirmed").sum()))
    first_row[2].metric("Pending", int((booking_status == "Pending").sum()))
    first_row[3].metric("Escalated", int((booking_status == "Escalated").sum()))
    second_row = st.columns(3)
    second_row[0].metric("Pending supplier confirmations", int(pending_supplier))
    second_row[1].metric("Pending hotel vouchers", int(pending_hotel_vouchers))
    second_row[2].metric("Open complaints", int((tickets["ticket_status"] != "Resolved").sum()))

    chart_left, chart_right = st.columns(2)
    with chart_left:
        st.subheader("Booking status")
        status_counts = (
            booking_status.value_counts().rename_axis("booking_status").reset_index(name="count")
        )
        if status_counts.empty:
            st.info("No booking data available.")
        else:
            chart = px.pie(
                status_counts,
                names="booking_status",
                values="count",
                color="booking_status",
                color_discrete_map={
                    "Confirmed": "#0f8f8f",
                    "Pending": "#e9a23b",
                    "Escalated": "#cf4b55",
                },
            )
            chart.update_layout(margin=dict(t=20, b=0, l=0, r=0), legend_title_text="Status")
            st.plotly_chart(chart, width="stretch")
    with chart_right:
        st.subheader("Bookings by service category")
        category_counts = (
            bookings["service_type"]
            .value_counts()
            .rename_axis("service_type")
            .reset_index(name="count")
        )
        if category_counts.empty:
            st.info("No booking data available.")
        else:
            chart = px.bar(
                category_counts,
                x="service_type",
                y="count",
                color="service_type",
                color_discrete_sequence=["#0f2747", "#0f8f8f", "#4d7ea8"],
            )
            chart.update_layout(
                showlegend=False,
                margin=dict(t=20, b=0, l=0, r=0),
                xaxis_title="",
                yaxis_title="Bookings",
            )
            st.plotly_chart(chart, width="stretch")

    st.subheader("Recent bookings")
    recent = bookings.copy()
    if not recent.empty:
        recent["booking_date"] = pd.to_datetime(recent["booking_date"], errors="coerce")
        recent = recent.sort_values("booking_date", ascending=False).head(8)
        recent["booking_date"] = recent["booking_date"].dt.date.astype(str)
    display_bookings(recent)


def booking_management(bookings: pd.DataFrame) -> None:
    st.title("Booking Management")
    st.caption(
        "Search, add, and update bookings. Changes are saved to `data/bookings.csv` immediately."
    )
    if not write_operations_enabled():
        st.info("Public demo mode: booking changes are disabled and shared data is read-only.")

    filter_left, filter_center, filter_right = st.columns([2, 1, 1])
    query = filter_left.text_input(
        "Search bookings", placeholder="Booking ID, customer, destination, supplier..."
    )
    status_filter = filter_center.multiselect("Booking status", BOOKING_STATUSES)
    service_filter = filter_right.multiselect("Service type", SERVICE_TYPES)
    filtered = literal_search(bookings, query)
    if status_filter:
        filtered = filtered[filtered["booking_status"].isin(status_filter)]
    if service_filter:
        filtered = filtered[filtered["service_type"].isin(service_filter)]
    st.caption(f"Showing {len(filtered)} of {len(bookings)} bookings")
    display_bookings(filtered)

    add_tab, update_tab = st.tabs(["Add booking", "Update booking"])
    with add_tab:
        render_add_booking(bookings)
    with update_tab:
        render_update_booking(bookings)


def render_add_booking(bookings: pd.DataFrame) -> None:
    """Validate and persist a new booking."""
    with st.form(f"add_booking_form_{st.session_state.get('booking_form_version', 0)}"):
        col1, col2, col3 = st.columns(3)
        booking_id = col1.text_input(
            "Booking ID",
            value=next_id(bookings, "BKG"),
            help="Generated ID can be edited, but duplicates are rejected.",
        )
        customer_name = col2.text_input("Customer name")
        travel_agent = col3.text_input("Travel agent")
        supplier_name = col1.text_input("Supplier name")
        service_type = col2.selectbox("Service type", SERVICE_TYPES)
        destination = col3.text_input("Destination")
        booking_date = col1.date_input("Booking date", value=date.today())
        travel_date = col2.date_input("Travel date", value=date.today())
        booking_amount = col3.number_input(
            "Booking amount (INR)", min_value=0.0, step=500.0, format="%.2f"
        )
        booking_status = col1.selectbox("Booking status", BOOKING_STATUSES)
        payment_status = col2.selectbox("Payment status", PAYMENT_STATUSES)
        voucher_status = col3.selectbox("Voucher status", VOUCHER_STATUSES)
        supplier_confirmation = col1.selectbox("Supplier confirmation", SUPPLIER_STATUSES)
        remarks = st.text_area("Remarks", placeholder="Optional internal note")
        submitted = st.form_submit_button(
            "Save booking", type="primary", disabled=not write_operations_enabled()
        )
    if submitted:
        record = {
            "booking_id": booking_id.strip(),
            "customer_name": customer_name.strip(),
            "travel_agent": travel_agent.strip(),
            "supplier_name": supplier_name.strip(),
            "service_type": service_type,
            "destination": destination.strip(),
            "booking_date": booking_date.isoformat(),
            "travel_date": travel_date.isoformat(),
            "booking_amount": booking_amount,
            "booking_status": booking_status,
            "payment_status": payment_status,
            "voucher_status": voucher_status,
            "supplier_confirmation": supplier_confirmation,
            "remarks": remarks.strip(),
        }
        errors = validate_booking(record, set(bookings["booking_id"].astype(str)))
        if errors:
            for error in errors:
                st.error(error)
        else:
            append_record(BOOKINGS_PATH, BOOKING_COLUMNS, record)
            st.session_state["booking_form_version"] = (
                st.session_state.get("booking_form_version", 0) + 1
            )
            save_notice(f"Booking {record['booking_id']} saved.")
            st.rerun()


def render_update_booking(bookings: pd.DataFrame) -> None:
    """Edit a selected booking with optimistic concurrency protection."""
    if bookings.empty:
        st.info("Add a booking before attempting an update.")
    else:
        booking_id = st.selectbox(
            "Select booking to update",
            bookings["booking_id"].astype(str).tolist(),
            key="update_booking_id",
        )
        current = bookings.loc[bookings["booking_id"] == booking_id].iloc[0]
        with st.form(f"update_booking_form_{booking_id}"):
            col1, col2, col3 = st.columns(3)
            new_booking_status = col1.selectbox(
                "Booking status",
                BOOKING_STATUSES,
                index=option_index(BOOKING_STATUSES, current["booking_status"]),
            )
            new_payment_status = col2.selectbox(
                "Payment status",
                PAYMENT_STATUSES,
                index=option_index(PAYMENT_STATUSES, current["payment_status"]),
            )
            new_voucher_status = col3.selectbox(
                "Voucher status",
                VOUCHER_STATUSES,
                index=option_index(VOUCHER_STATUSES, current["voucher_status"]),
            )
            new_supplier_status = col1.selectbox(
                "Supplier confirmation",
                SUPPLIER_STATUSES,
                index=option_index(SUPPLIER_STATUSES, current["supplier_confirmation"]),
            )
            new_remarks = st.text_area("Remarks", value=str(current["remarks"]))
            update_submitted = st.form_submit_button(
                "Save status update", type="primary", disabled=not write_operations_enabled()
            )
        if update_submitted:
            update_record(
                BOOKINGS_PATH,
                BOOKING_COLUMNS,
                "booking_id",
                booking_id,
                {
                    "booking_status": new_booking_status,
                    "payment_status": new_payment_status,
                    "voucher_status": new_voucher_status,
                    "supplier_confirmation": new_supplier_status,
                    "remarks": new_remarks.strip(),
                },
                current.to_dict(),
            )
            save_notice(f"Booking {booking_id} updated.")
            st.rerun()


def support_and_escalations(bookings: pd.DataFrame, tickets: pd.DataFrame) -> None:
    st.title("Customer Support & Escalations")
    st.info(
        "Rule-based automation only: keyword rules suggest a category, priority, action, and draft response. An operator must review all content; this app never sends messages or approves refunds."
    )
    if not write_operations_enabled():
        st.info("Public demo mode: ticket creation and ticket edits are disabled.")
    if st.session_state.pop("clear_support_form", False):
        for key in [
            "support_suggestion",
            "draft_category",
            "draft_priority",
            "draft_action",
            "draft_response",
            "support_complaint",
            "draft_context",
        ]:
            st.session_state.pop(key, None)
    if bookings.empty:
        st.warning("Create a booking before logging a complaint.")
        return

    booking_lookup = bookings.set_index("booking_id")["customer_name"].astype(str).to_dict()
    selected_booking_id = st.selectbox(
        "Booking associated with complaint",
        list(booking_lookup),
        format_func=lambda booking_id: f"{booking_id} - {booking_lookup[booking_id]}",
    )
    if st.session_state.get("complaint_booking") != selected_booking_id:
        st.session_state["support_complaint"] = ""
        st.session_state["complaint_booking"] = selected_booking_id
    complaint_text = st.text_area(
        "Customer complaint",
        key="support_complaint",
        placeholder="Describe the issue in the customer's words.",
    )
    sync_complaint_draft(
        st.session_state, selected_booking_id, booking_lookup[selected_booking_id], complaint_text
    )
    if st.button("Analyze with rules"):
        if not complaint_text.strip():
            st.error("Enter a complaint before running the rule-based analysis.")
        else:
            suggestion = classify_complaint(complaint_text, booking_lookup[selected_booking_id])
            st.session_state["draft_category"] = suggestion["category"]
            st.session_state["draft_priority"] = suggestion["priority"]
            st.session_state["draft_action"] = suggestion["action"]
            st.session_state["draft_response"] = suggestion["response"]

    with st.form("create_ticket_form"):
        left, right = st.columns(2)
        category = left.selectbox(
            "Operator-reviewed classification", CATEGORIES, key="draft_category"
        )
        priority = right.selectbox("Suggested priority", PRIORITIES, key="draft_priority")
        action = st.text_input("Recommended next operational action", key="draft_action")
        response = st.text_area(
            "Professional response draft (not sent)", key="draft_response", height=150
        )
        ticket_status = st.selectbox("Ticket status", TICKET_STATUSES, index=0)
        create_ticket = st.form_submit_button(
            "Save complaint ticket", type="primary", disabled=not write_operations_enabled()
        )
    if create_ticket:
        if (
            not complaint_text.strip()
            or len(complaint_text) > 5000
            or not action.strip()
            or not response.strip()
        ):
            st.error("Enter a complaint (up to 5,000 characters), an action and a response.")
        else:
            now = local_now().floor("s").isoformat(sep=" ")
            ticket = {
                "ticket_id": next_id(tickets, "TKT"),
                "booking_id": selected_booking_id,
                "customer_name": booking_lookup[selected_booking_id],
                "complaint_text": complaint_text.strip(),
                "complaint_category": category,
                "priority": priority,
                "suggested_action": action.strip(),
                "suggested_response": response.strip(),
                "ticket_status": ticket_status,
                "created_at": now,
                "updated_at": now,
                "resolved_at": now if ticket_status == "Resolved" else "",
            }
            append_record(TICKETS_PATH, TICKET_COLUMNS, ticket)
            save_notice(
                f"Ticket {ticket['ticket_id']} saved. No message was sent and no refund was approved."
            )
            st.session_state["clear_support_form"] = True
            st.rerun()

    render_existing_tickets(tickets)


def render_existing_tickets(tickets: pd.DataFrame) -> None:
    """Display the SLA queue and review a selected ticket."""
    st.divider()
    st.subheader("Existing tickets")
    flagged_tickets = add_sla_flags(tickets)
    if not flagged_tickets.empty:
        overdue = int((flagged_tickets["sla_flag"] == "Overdue").sum())
        st.caption(
            f"Demonstration SLA: unresolved tickets are flagged overdue after 24 hours. Current overdue tickets: {overdue}."
        )
        display_columns = [
            "ticket_id",
            "booking_id",
            "complaint_category",
            "priority",
            "ticket_status",
            "created_at",
            "sla_flag",
        ]
        st.dataframe(flagged_tickets[display_columns], width="stretch", hide_index=True, height=300)
        with st.expander("Review and update a ticket"):
            ticket_id = st.selectbox("Ticket", tickets["ticket_id"].astype(str).tolist())
            current = tickets.loc[tickets["ticket_id"] == ticket_id].iloc[0]
            with st.form(f"update_ticket_form_{ticket_id}"):
                category = st.selectbox(
                    "Classification",
                    CATEGORIES,
                    index=option_index(CATEGORIES, current["complaint_category"]),
                )
                priority = st.selectbox(
                    "Priority", PRIORITIES, index=option_index(PRIORITIES, current["priority"])
                )
                action = st.text_input(
                    "Next operational action", value=str(current["suggested_action"])
                )
                response = st.text_area(
                    "Response draft (not sent)",
                    value=str(current["suggested_response"]),
                    height=150,
                )
                status = st.selectbox(
                    "Ticket status",
                    TICKET_STATUSES,
                    index=option_index(TICKET_STATUSES, current["ticket_status"]),
                )
                save_ticket = st.form_submit_button(
                    "Save ticket review", disabled=not write_operations_enabled()
                )
            if save_ticket:
                if not action.strip() or not response.strip():
                    st.error("Enter an operational action and response draft.")
                    return
                update_record(
                    TICKETS_PATH,
                    TICKET_COLUMNS,
                    "ticket_id",
                    ticket_id,
                    {
                        "complaint_category": category,
                        "priority": priority,
                        "suggested_action": action.strip(),
                        "suggested_response": response.strip(),
                        "ticket_status": status,
                        "updated_at": local_now().floor("s").isoformat(sep=" "),
                    },
                    current.to_dict(),
                )
                save_notice(f"Ticket {ticket_id} updated.")
                st.rerun()
    else:
        st.info("No complaints have been logged yet.")


def business_impact(
    bookings: pd.DataFrame,
    tickets: pd.DataFrame,
    benchmark_results: pd.DataFrame,
    test_complaints: pd.DataFrame,
) -> None:
    """Show transparent demonstration metrics, operator-entered benchmarks, and rule evaluation."""
    st.title("Business Impact & Performance Evaluation")
    st.caption(
        "Synthetic-data demonstration. Benchmarks are calculated only from timings you enter; no performance results are generated automatically."
    )
    kpis = calculate_kpis(bookings, tickets)
    risks = detect_operational_risks(bookings, tickets)

    st.subheader("Operational KPIs")
    st.caption(
        "Rates and time metrics exclude unavailable denominators or timestamps. See the metric table for each denominator and assumption."
    )
    kpi_values = kpis.set_index("metric")["value"].to_dict()

    def kpi_display(name: str, suffix: str = "") -> str:
        value = kpi_values.get(name)
        return "N/A" if pd.isna(value) else f"{value}{suffix}"

    row_one = st.columns(4)
    row_one[0].metric("Booking confirmation rate", kpi_display("Booking confirmation rate", "%"))
    row_one[1].metric("Pending voucher rate", kpi_display("Pending voucher rate", "%"))
    row_one[2].metric("Supplier confirmation rate", kpi_display("Supplier confirmation rate", "%"))
    row_one[3].metric("Open ticket count", kpi_display("Open ticket count"))
    row_two = st.columns(3)
    row_two[0].metric("Overdue ticket count", kpi_display("Overdue ticket count"))
    row_two[1].metric("Average resolution time", kpi_display("Average resolution time", " hours"))
    row_two[2].metric("SLA compliance rate", kpi_display("SLA compliance rate", "%"))
    with st.expander("Metric definitions and denominators"):
        st.dataframe(kpis[["metric", "denominator"]], width="stretch", hide_index=True)
        st.caption(
            "Resolution metrics use `resolved_at`. Legacy tickets without a reliable resolution time are excluded. Reopened tickets are measured from original creation to their latest resolution."
        )

    st.subheader("Operational risk detection")
    st.caption(
        "Date-only assumption: travel dates are treated as local calendar dates; a pending voucher dated today or tomorrow is conservatively flagged as within the next 24-hour operational window."
    )
    risk_left, risk_right = st.columns([1, 2])
    risk_levels = ["Critical", "High", "SLA breached", "Open complaint", "Needs review", "Normal"]
    selected_levels = risk_left.multiselect(
        "Risk level", risk_levels, default=risk_levels, key="risk_levels"
    )
    booking_query = risk_right.text_input("Filter by booking ID or issue", key="risk_query")
    visible_risks = risks[risks["risk_level"].isin(selected_levels)].copy()
    visible_risks = literal_search(visible_risks, booking_query)
    st.dataframe(visible_risks, width="stretch", hide_index=True, height=340)

    benchmark_tab, evaluation_tab, report_tab = st.tabs(
        [
            "Manual vs Software-Assisted Benchmark",
            "Complaint Classification Evaluation",
            "Business Impact Report",
        ]
    )
    with benchmark_tab:
        render_benchmark(benchmark_results)
    with evaluation_tab:
        render_classification_evaluation(test_complaints)
    with report_tab:
        render_impact_report(kpis, risks, benchmark_results, test_complaints)


def render_benchmark(benchmark_results: pd.DataFrame) -> None:
    """Collect observations and display the latest saved comparison."""
    st.subheader("Measure a real task yourself")
    st.caption(
        "Enter three actual timings in minutes for the same task, performed under comparable conditions. Do not enter estimates."
    )
    with st.form("benchmark_form"):
        task_name = st.text_input(
            "Task measured", placeholder="Example: Check a pending hotel voucher"
        )
        manual_column, software_column = st.columns(2)
        with manual_column:
            st.markdown("**Manual method (minutes)**")
            manual_times = [
                st.number_input("Manual trial 1", min_value=0.0, step=0.1, format="%.1f"),
                st.number_input("Manual trial 2", min_value=0.0, step=0.1, format="%.1f"),
                st.number_input("Manual trial 3", min_value=0.0, step=0.1, format="%.1f"),
            ]
        with software_column:
            st.markdown("**Software-assisted method (minutes)**")
            software_times = [
                st.number_input(
                    "Software-assisted trial 1", min_value=0.0, step=0.1, format="%.1f"
                ),
                st.number_input(
                    "Software-assisted trial 2", min_value=0.0, step=0.1, format="%.1f"
                ),
                st.number_input(
                    "Software-assisted trial 3", min_value=0.0, step=0.1, format="%.1f"
                ),
            ]
        save_benchmark = st.form_submit_button(
            "Calculate and save measured benchmark",
            type="primary",
            disabled=not write_operations_enabled(),
        )
    if save_benchmark:
        signature = (task_name.strip(), tuple(manual_times), tuple(software_times))
        if not task_name.strip():
            st.error("Enter the task you measured.")
        elif st.session_state.get("last_benchmark_submission") == signature:
            st.info(
                "These measurements were already saved in this session. Use a new task description for a new experiment."
            )
        elif any(timing <= 0 for timing in manual_times + software_times):
            st.error("Enter a measured time greater than zero for all six trials.")
        else:
            record = benchmark_record(task_name, manual_times, software_times)
            append_record(BENCHMARK_PATH, BENCHMARK_COLUMNS, record)
            st.session_state["last_benchmark_submission"] = signature
            save_notice("Measured benchmark saved to data/benchmark_results.csv.")
            st.rerun()
    if benchmark_results.empty:
        st.info(
            "No benchmark has been saved. Enter six measured timings above to create a comparison."
        )
    else:
        latest = benchmark_results.iloc[-1]
        comparison = pd.DataFrame(
            {
                "method": ["Manual", "Software-assisted"],
                "average_minutes": [
                    latest["average_manual_minutes"],
                    latest["average_software_minutes"],
                ],
            }
        )
        chart = px.bar(
            comparison,
            x="method",
            y="average_minutes",
            color="method",
            text="average_minutes",
            color_discrete_map={"Manual": "#0f2747", "Software-assisted": "#0f8f8f"},
        )
        chart.update_layout(
            showlegend=False,
            xaxis_title="",
            yaxis_title="Average time (minutes)",
            margin=dict(t=20, b=0, l=0, r=0),
        )
        st.plotly_chart(chart, width="stretch")
        metric_left, metric_middle, metric_right = st.columns(3)
        metric_left.metric(
            "Average manual time", f"{float(latest['average_manual_minutes']):.2f} min"
        )
        metric_middle.metric(
            "Average software-assisted time", f"{float(latest['average_software_minutes']):.2f} min"
        )
        metric_right.metric("Time reduction", f"{float(latest['time_reduction_percent']):.1f}%")
        st.metric("Absolute time saved", f"{float(latest['time_saved_minutes']):.2f} min")
        st.caption(
            "Latest saved measurement shown. These are operator-entered observations, not claimed product performance."
        )
        st.dataframe(benchmark_results, width="stretch", hide_index=True, height=240)


def render_classification_evaluation(test_complaints: pd.DataFrame) -> None:
    """Review expected labels and inspect the existing rule predictions."""
    st.subheader("Rule-based complaint classification evaluation")
    st.caption(
        "This is an evaluation of the existing keyword rules, not an AI-model evaluation. Review or correct the synthetic expected labels before saving them."
    )
    reviewed_labels = st.data_editor(
        test_complaints,
        width="stretch",
        hide_index=True,
        num_rows="fixed",
        key="complaint_label_editor",
        disabled=(True if not write_operations_enabled() else ["complaint_id", "complaint_text"]),
        column_config={
            "expected_category": st.column_config.SelectboxColumn(
                "Expected category", options=CATEGORIES, required=True
            ),
            "expected_priority": st.column_config.SelectboxColumn(
                "Expected priority", options=PRIORITIES, required=True
            ),
        },
    )
    if st.button("Save reviewed expected labels", disabled=not write_operations_enabled()):
        if (
            reviewed_labels["expected_category"].isin(CATEGORIES).all()
            and reviewed_labels["expected_priority"].isin(PRIORITIES).all()
        ):
            save_reviewed_labels(reviewed_labels, test_complaints)
            save_notice("Reviewed labels saved to data/test_complaints.csv.")
            st.rerun()
        else:
            st.error("Each expected category and priority must use one of the listed values.")
    evaluation_results = evaluate_classification(reviewed_labels)
    total_cases = len(evaluation_results)
    correct_cases = (
        int((evaluation_results["classification_result"] == "Correct").sum()) if total_cases else 0
    )
    accuracy = (correct_cases / total_cases * 100) if total_cases else None
    left, middle, right = st.columns(3)
    left.metric("Category accuracy", "N/A" if accuracy is None else f"{accuracy:.1f}%")
    middle.metric("Correct classifications", correct_cases)
    right.metric("Incorrect classifications", total_cases - correct_cases)
    result_filter = st.radio(
        "Show", ["All", "Correct", "Incorrect"], horizontal=True, key="evaluation_filter"
    )
    if result_filter != "All":
        evaluation_results = evaluation_results[
            evaluation_results["classification_result"] == result_filter
        ]
    st.dataframe(evaluation_results, width="stretch", hide_index=True, height=350)


def render_impact_report(
    kpis: pd.DataFrame,
    risks: pd.DataFrame,
    benchmark_results: pd.DataFrame,
    test_complaints: pd.DataFrame,
) -> None:
    """Export the saved evaluation snapshot."""
    st.subheader("Download the Business Impact Report")
    report_evaluation = evaluate_classification(test_complaints)
    st.caption(
        "The workbook contains current KPI calculations, all risk rows, saved benchmark records (if any), and the rule-based classification evaluation."
    )
    st.download_button(
        "Download Excel Business Impact Report",
        data=business_impact_excel_bytes(kpis, risks, benchmark_results, report_evaluation),
        file_name="travelops_business_impact_report.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        type="primary",
    )


def reports(bookings: pd.DataFrame, tickets: pd.DataFrame) -> None:
    st.title("Reports")
    st.caption(
        "Download operational reports as CSV or Excel. Data is synthetic and intended for demonstration only."
    )
    report_name = st.selectbox(
        "Report",
        [
            "Booking Status Report",
            "Pending Supplier Confirmations",
            "Pending Vouchers",
            "Unresolved Customer Complaints",
        ],
    )
    if report_name == "Booking Status Report":
        frame, filename = bookings, "booking_status_report"
    elif report_name == "Pending Supplier Confirmations":
        frame, filename = (
            bookings[bookings["supplier_confirmation"] == "Awaiting"],
            "pending_supplier_confirmations",
        )
    elif report_name == "Pending Vouchers":
        frame, filename = bookings[bookings["voucher_status"] == "Pending"], "pending_vouchers"
    else:
        frame, filename = (
            add_sla_flags(tickets[tickets["ticket_status"] != "Resolved"]),
            "unresolved_customer_complaints",
        )
    st.metric("Records in report", len(frame))
    st.dataframe(frame, width="stretch", hide_index=True, height=400)
    csv_data = csv_bytes(frame)
    download_left, download_right = st.columns(2)
    download_left.download_button(
        "Download CSV", csv_data, file_name=f"{filename}.csv", mime="text/csv", width="stretch"
    )
    download_right.download_button(
        "Download Excel",
        excel_bytes(frame, filename),
        file_name=f"{filename}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        width="stretch",
    )


def save_reviewed_labels(reviewed: pd.DataFrame, expected: pd.DataFrame) -> None:
    """Protect manually reviewed labels from concurrent overwrite."""

    def change(current: pd.DataFrame) -> pd.DataFrame:
        if not current.fillna("").astype(str).equals(expected.fillna("").astype(str)):
            raise DataError("Test labels changed in another session. Refresh before saving.")
        return reviewed

    mutate_csv(TEST_COMPLAINTS_PATH, TEST_COMPLAINT_COLUMNS, change)


def main() -> None:
    st.set_page_config(page_title="TravelOps Lite", page_icon="✈️", layout="wide")
    st.markdown(
        """
        <style>
        .stApp { background: #f7fafc; }
        [data-testid="stSidebar"] { background: #0f2747; }
        [data-testid="stSidebar"] * { color: #ffffff; }
        [data-testid="stMetric"] { background: #ffffff; border-left: 4px solid #0f8f8f; border-radius: 7px; padding: 14px; }
        h1, h2, h3 { color: #0f2747; }
        </style>
    """,
        unsafe_allow_html=True,
    )
    with st.sidebar:
        st.title("TravelOps Lite")
        st.caption("Travel Booking & Escalation Management")
        page = st.radio(
            "Navigate",
            [
                "Dashboard",
                "Booking Management",
                "Customer Support & Escalations",
                "Reports",
                "Business Impact & Performance",
            ],
        )
        st.divider()
        st.caption("Synthetic-data demonstration")
    notice = st.session_state.pop("save_notice", None)
    if notice:
        st.success(notice)
    try:
        render_page(page)
    except DataError as error:
        st.error(str(error))
    except (OSError, ValueError, TypeError) as error:
        logging.getLogger(__name__).warning("Page data operation failed: %s", type(error).__name__)
        st.error("Unable to read or save data. Check file permissions and CSV formats, then retry.")


def render_page(page: str) -> None:
    """Load each page from disk; errors are handled by the presentation boundary."""
    bookings = load_csv(BOOKINGS_PATH, BOOKING_COLUMNS)
    tickets = load_csv(TICKETS_PATH, TICKET_COLUMNS)
    benchmark_results = load_csv(BENCHMARK_PATH, BENCHMARK_COLUMNS)
    test_complaints = load_csv(TEST_COMPLAINTS_PATH, TEST_COMPLAINT_COLUMNS)
    if page == "Dashboard":
        dashboard(bookings, tickets)
    elif page == "Booking Management":
        booking_management(bookings)
    elif page == "Customer Support & Escalations":
        support_and_escalations(bookings, tickets)
    elif page == "Reports":
        reports(bookings, tickets)
    else:
        business_impact(bookings, tickets, benchmark_results, test_complaints)


if __name__ == "__main__":
    main()
