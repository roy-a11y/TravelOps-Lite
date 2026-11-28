"""Generate reproducible, fictional data for the TravelOps Lite demonstration."""

from __future__ import annotations

import argparse
import random
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd

from utils import (
    BOOKING_COLUMNS,
    TICKET_COLUMNS,
    DataError,
    _atomic_write,
    backup_csv,
    classify_complaint,
    file_lock,
    validate_frame,
)

RANDOM_SEED = 20261127
DATA_DIR = Path(__file__).parent / "data"


def build_bookings() -> pd.DataFrame:
    rng = random.Random(RANDOM_SEED)
    customers = [
        "Aarav Mehta",
        "Diya Kapoor",
        "Kabir Shah",
        "Anaya Iyer",
        "Vihaan Rao",
        "Myra Patel",
        "Arjun Nair",
        "Isha Verma",
        "Reyansh Gupta",
        "Tara Bose",
    ]
    agents = ["Skyline Travels", "BlueMap Holidays", "RouteCraft", "Orbit Desk", "TripNest"]
    suppliers = [
        "Aurora Stays",
        "CloudWing Airlines",
        "Saffron Tours",
        "Harbor Hotels",
        "Summit Escapes",
    ]
    destinations = ["Goa", "Jaipur", "Kochi", "Dubai", "Bangkok", "Manali", "Singapore", "Udaipur"]
    services = ["Hotel", "Flight", "Holiday Package"]
    rows = []
    base_date = date(2026, 10, 1)
    for number in range(1001, 1051):
        booking_date = base_date + timedelta(days=rng.randrange(58))
        travel_date = booking_date + timedelta(days=rng.randrange(7, 100))
        status = rng.choices(["Confirmed", "Pending", "Escalated"], weights=[62, 28, 10], k=1)[0]
        rows.append(
            {
                "booking_id": f"BKG-{number}",
                "customer_name": rng.choice(customers),
                "travel_agent": rng.choice(agents),
                "supplier_name": rng.choice(suppliers),
                "service_type": rng.choice(services),
                "destination": rng.choice(destinations),
                "booking_date": booking_date.isoformat(),
                "travel_date": travel_date.isoformat(),
                "booking_amount": rng.randrange(8500, 95000, 500),
                "booking_status": status,
                "payment_status": rng.choices(["Paid", "Pending"], weights=[72, 28], k=1)[0],
                "voucher_status": rng.choices(["Issued", "Pending"], weights=[68, 32], k=1)[0],
                "supplier_confirmation": rng.choices(
                    ["Confirmed", "Awaiting"], weights=[70, 30], k=1
                )[0],
                "remarks": "Synthetic demonstration record.",
            }
        )
        # An issued voucher requires supplier confirmation in this synthetic scenario.
        if rows[-1]["voucher_status"] == "Issued":
            rows[-1]["supplier_confirmation"] = "Confirmed"
        if status == "Confirmed":
            rows[-1]["supplier_confirmation"] = "Confirmed"
    return pd.DataFrame(rows, columns=BOOKING_COLUMNS)


def build_tickets(bookings: pd.DataFrame) -> pd.DataFrame:
    rng = random.Random(RANDOM_SEED + 1)
    complaints = [
        "My voucher has not arrived yet.",
        "I was charged twice for my booking.",
        "Please request a refund due to cancellation.",
        "The hotel supplier has not confirmed the room.",
        "My flight booking failed after payment.",
        "Can you share the final itinerary?",
    ]
    # Fixed reference time makes every generated field reproducible across runs.
    now = datetime(2026, 11, 27, 12, 0, 0)
    rows = []
    for number, (_, booking) in enumerate(
        bookings.sample(15, random_state=RANDOM_SEED).iterrows(), start=2001
    ):
        text = rng.choice(complaints)
        suggestion = classify_complaint(text, booking["customer_name"])
        status = rng.choices(
            ["Open", "In Progress", "Escalated", "Resolved"], weights=[35, 25, 15, 25], k=1
        )[0]
        created = now - timedelta(hours=rng.choice([4, 8, 18, 27, 36, 54, 72]))
        created = max(created, datetime.fromisoformat(booking["booking_date"]))
        finished = created + (now - created) * rng.uniform(0.25, 0.9)
        finished = finished.replace(microsecond=0)
        rows.append(
            {
                "ticket_id": f"TKT-{number}",
                "booking_id": booking["booking_id"],
                "customer_name": booking["customer_name"],
                "complaint_text": text,
                "complaint_category": suggestion["category"],
                "priority": suggestion["priority"],
                "suggested_action": suggestion["action"],
                "suggested_response": suggestion["response"],
                "ticket_status": status,
                "created_at": created.isoformat(sep=" "),
                "updated_at": (finished if status == "Resolved" else created).isoformat(sep=" "),
                "resolved_at": finished.isoformat(sep=" ") if status == "Resolved" else "",
            }
        )
    return pd.DataFrame(rows, columns=TICKET_COLUMNS)


def seed_sample_data(data_dir: Path = DATA_DIR, reset: bool = False) -> None:
    """Protect existing data by default; explicit resets back up both originals."""
    data_dir.mkdir(parents=True, exist_ok=True)
    bookings_path, tickets_path = data_dir / "bookings.csv", data_dir / "tickets.csv"
    bookings = build_bookings()
    tickets = build_tickets(bookings)
    validate_frame(bookings, BOOKING_COLUMNS)
    validate_frame(tickets, TICKET_COLUMNS)
    # A fixed lock order prevents two reset processes from deadlocking.
    with file_lock(bookings_path), file_lock(tickets_path):
        existing = [path for path in (bookings_path, tickets_path) if path.exists()]
        if existing and not reset:
            raise DataError(
                "Data already exists. Use --reset explicitly to replace it after backup."
            )
        for path in existing:
            backup_csv(path)
        _atomic_write(bookings, bookings_path)
        _atomic_write(tickets, tickets_path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--reset", action="store_true", help="Back up and replace booking and ticket data"
    )
    args = parser.parse_args()
    try:
        seed_sample_data(reset=args.reset)
    except DataError as error:
        parser.exit(1, f"{error}\n")
    print("Created 50 synthetic bookings and 15 synthetic customer complaints.")
