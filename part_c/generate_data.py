"""Deterministic synthetic dataset generator for Part C orders and support tickets.

Reconstructs and preserves the 4 starter orders (`DB10231`–`DB10234`) and 2 starter
tickets (`T501`–`T502`) from the assignment specification, then generates reproducible
synthetic records under ``part_c/data/``.
"""

from __future__ import annotations

import argparse
import csv
import random
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Sequence

DEFAULT_SEED = 20261126
DEFAULT_ORDER_COUNT = 1000
DEFAULT_ORDERS_PATH = Path("part_c/data/orders.csv")
DEFAULT_TICKETS_PATH = Path("part_c/data/tickets.csv")
DATASET_REFERENCE_TIME = datetime(2026, 12, 15, 18, 0, 0)
DEFAULT_REFERENCE_TIME = DATASET_REFERENCE_TIME

ORDER_HEADERS: tuple[str, ...] = (
    "order_id",
    "customer_phone",
    "customer_name",
    "created_at",
    "status",
    "courier",
    "awb",
    "pincode",
    "items",
    "total",
)

TICKET_HEADERS: tuple[str, ...] = (
    "ticket_id",
    "customer_phone",
    "created_at",
    "channel",
    "message",
    "status",
)

VALID_ORDER_STATUSES: tuple[str, ...] = ("packed", "shipped", "delivered", "returned")
VALID_TICKET_STATUSES: tuple[str, ...] = ("open", "closed")
VALID_TICKET_CHANNELS: tuple[str, ...] = ("whatsapp", "email", "chat", "phone")

STARTER_ORDERS: tuple[dict[str, str], ...] = (
    {
        "order_id": "DB10231",
        "customer_phone": "9876500011",
        "customer_name": "Asha R",
        "created_at": "2026-11-20T10:12:00",
        "status": "shipped",
        "courier": "Delhivery",
        "awb": "DL883201",
        "pincode": "560034",
        "items": "Cold Brew 6-pack x1",
        "total": "540",
    },
    {
        "order_id": "DB10232",
        "customer_phone": "9876500022",
        "customer_name": "Rohit K",
        "created_at": "2026-11-21T14:40:00",
        "status": "delivered",
        "courier": "BlueDart",
        "awb": "BD772110",
        "pincode": "400050",
        "items": "Beans 250g x2",
        "total": "798",
    },
    {
        "order_id": "DB10233",
        "customer_phone": "9876500011",
        "customer_name": "Asha R",
        "created_at": "2026-11-25T09:05:00",
        "status": "packed",
        "courier": "",
        "awb": "",
        "pincode": "560034",
        "items": "Instant Coffee x3",
        "total": "747",
    },
    {
        "order_id": "DB10234",
        "customer_phone": "9876500033",
        "customer_name": "Meera S",
        "created_at": "2026-11-18T18:22:00",
        "status": "returned",
        "courier": "Delhivery",
        "awb": "DL883355",
        "pincode": "110017",
        "items": "Cold Brew 6-pack x1",
        "total": "540",
    },
)

STARTER_TICKETS: tuple[dict[str, str], ...] = (
    {
        "ticket_id": "T501",
        "customer_phone": "9876500011",
        "created_at": "2026-11-26T11:00:00",
        "channel": "whatsapp",
        "message": "where is my order??",
        "status": "open",
    },
    {
        "ticket_id": "T502",
        "customer_phone": "9876500033",
        "created_at": "2026-11-26T12:30:00",
        "channel": "email",
        "message": "I never got my coffee, refund please",
        "status": "open",
    },
)

_FIRST_NAMES: tuple[str, ...] = (
    "Aarav",
    "Aditi",
    "Akash",
    "Ananya",
    "Arjun",
    "Bhavna",
    "Chetan",
    "Deepak",
    "Devika",
    "Divya",
    "Gaurav",
    "Harsh",
    "Isha",
    "Karan",
    "Kavya",
    "Kriti",
    "Manish",
    "Meenakshi",
    "Nandini",
    "Neha",
    "Nikhil",
    "Pallavi",
    "Pooja",
    "Pranav",
    "Priya",
    "Rahul",
    "Rajesh",
    "Riya",
    "Rohan",
    "Sakshi",
    "Sameer",
    "Sanjana",
    "Shreya",
    "Siddharth",
    "Sneha",
    "Tanvi",
    "Varun",
    "Vidya",
    "Vikram",
    "Yash",
)

_LAST_INITIALS: tuple[str, ...] = (
    "A",
    "B",
    "C",
    "D",
    "G",
    "I",
    "J",
    "K",
    "M",
    "N",
    "P",
    "R",
    "S",
    "T",
    "V",
)

_PINCODES: tuple[str, ...] = (
    "560034",
    "400050",
    "110017",
    "500081",
    "600001",
    "411001",
    "700019",
    "380015",
    "302001",
    "226001",
    "682001",
    "160017",
)

_COURIERS: tuple[tuple[str, str], ...] = (
    ("Delhivery", "DL"),
    ("BlueDart", "BD"),
    ("Xpressbees", "XB"),
    ("Ecom Express", "EE"),
)

_PRODUCTS: tuple[tuple[str, int], ...] = (
    ("Cold Brew 6-pack", 540),
    ("Cold Brew Classic 200ml", 110),
    ("Cold Brew Hazelnut 200ml", 120),
    ("Cold Brew Vanilla Oat 200ml", 125),
    ("Beans 250g", 399),
    ("Malabar Roast 250g", 420),
    ("Espresso Blend 500g", 760),
    ("Instant Coffee", 249),
    ("Freeze-Dried Instant 100g", 449),
    ("Freeze-Dried Caramel 50g", 279),
)

_TICKET_MESSAGES: dict[str, tuple[str, ...]] = {
    "packed": (
        "When will my order be shipped?",
        "Order still shows packed since yesterday, please update",
        "Can you confirm dispatch details for my coffee order?",
    ),
    "shipped": (
        "Where is my order right now?",
        "Tracking has not updated for days, any ETA?",
        "My package seems delayed in transit, please help",
    ),
    "delivered": (
        "Package marked delivered but left with security, checking invoice",
        "Need GST invoice copy for my delivered coffee order",
        "Delivered bottle seal looked slightly loose, sharing feedback",
    ),
    "returned": (
        "I never received my order and tracking says returned, refund please",
        "Why was my shipment returned to origin?",
        "Please process refund or reship my returned order",
    ),
    "missing_order": (
        "Placed an order via UPI yesterday, not showing up under my phone",
        "Need help checking an order placed with an alternate number",
        "Can you check why my referral order isn't visible yet?",
    ),
}


@dataclass(frozen=True)
class _CustomerProfile:
    phone: str
    name: str
    pincode: str


def _build_customer_profiles(rng: random.Random, count: int) -> list[_CustomerProfile]:
    used_phones = {row["customer_phone"] for row in STARTER_ORDERS}
    profiles: list[_CustomerProfile] = []
    phone_num = 9876500100

    for idx in range(count):
        while str(phone_num) in used_phones:
            phone_num += 1
        phone = str(phone_num)
        used_phones.add(phone)
        phone_num += rng.randint(1, 17)

        first = _FIRST_NAMES[idx % len(_FIRST_NAMES)]
        last_initial = _LAST_INITIALS[(idx // len(_FIRST_NAMES) + rng.randrange(len(_LAST_INITIALS))) % len(_LAST_INITIALS)]
        pincode = rng.choice(_PINCODES)
        profiles.append(_CustomerProfile(phone=phone, name=f"{first} {last_initial}", pincode=pincode))

    return profiles


def _pick_items_and_total(rng: random.Random) -> tuple[str, int]:
    num_lines = 1 if rng.random() < 0.72 else 2
    chosen = rng.sample(_PRODUCTS, k=num_lines)
    parts: list[str] = []
    total = 0
    for product_name, unit_price in chosen:
        qty = rng.randint(1, 3)
        parts.append(f"{product_name} x{qty}")
        total += unit_price * qty
    return "; ".join(parts), total


def _generate_timestamp(
    rng: random.Random,
    *,
    status: str,
    historical_shipped: bool,
) -> str:
    # Anchor around November 2026 (matching starter rows) while including both >7-day
    # historical shipped orders and <=7-day recent shipped orders relative to Nov 26 and Dec 15.
    if historical_shipped:
        start_dt = datetime(2026, 11, 1, 8, 0, 0)
        end_dt = datetime(2026, 11, 18, 17, 59, 0)
    elif status == "shipped":
        if rng.random() < 0.65:
            start_dt = datetime(2026, 11, 20, 8, 0, 0)
            end_dt = datetime(2026, 11, 26, 16, 0, 0)
        else:
            start_dt = datetime(2026, 12, 9, 8, 0, 0)
            end_dt = datetime(2026, 12, 14, 18, 0, 0)
    elif status == "packed":
        start_dt = datetime(2026, 11, 23, 8, 0, 0)
        end_dt = datetime(2026, 12, 14, 18, 0, 0)
    else:
        start_dt = datetime(2026, 11, 1, 8, 0, 0)
        end_dt = datetime(2026, 11, 26, 17, 0, 0)

    span_seconds = int((end_dt - start_dt).total_seconds())
    dt = start_dt + timedelta(seconds=rng.randint(0, span_seconds))
    return dt.replace(microsecond=0).isoformat()


def generate_orders(
    *,
    total_orders: int = DEFAULT_ORDER_COUNT,
    seed: int = DEFAULT_SEED,
) -> tuple[list[dict[str, str]], list[_CustomerProfile]]:
    """Generate starter-preserving orders up to ``total_orders`` deterministically."""
    if total_orders < len(STARTER_ORDERS):
        raise ValueError(f"total_orders must be >= {len(STARTER_ORDERS)}, got {total_orders}.")

    rng = random.Random(seed)
    synthetic_needed = total_orders - len(STARTER_ORDERS)
    customer_count = max(50, synthetic_needed // 3)
    customers = _build_customer_profiles(rng, customer_count)

    used_awbs = {row["awb"] for row in STARTER_ORDERS if row["awb"]}
    awb_counter = 884000

    orders: list[dict[str, str]] = [dict(row) for row in STARTER_ORDERS]
    next_order_num = 10235

    for i in range(synthetic_needed):
        customer = customers[i % len(customers)] if i < len(customers) else rng.choice(customers)

        # Ensure weighted status mix including ample historical delayed shipped orders.
        roll = rng.random()
        historical_shipped = False
        if roll < 0.18:
            status = "packed"
        elif roll < 0.46:
            status = "shipped"
            historical_shipped = (i % 2 == 0)
        elif roll < 0.90:
            status = "delivered"
        else:
            status = "returned"

        if status == "packed":
            courier = ""
            awb = ""
        else:
            courier, prefix = rng.choice(_COURIERS)
            while True:
                awb_counter += rng.randint(3, 29)
                candidate = f"{prefix}{awb_counter}"
                if candidate not in used_awbs:
                    used_awbs.add(candidate)
                    awb = candidate
                    break

        items, total = _pick_items_and_total(rng)
        created_at = _generate_timestamp(
            rng,
            status=status,
            historical_shipped=historical_shipped,
        )

        orders.append(
            {
                "order_id": f"DB{next_order_num}",
                "customer_phone": customer.phone,
                "customer_name": customer.name,
                "created_at": created_at,
                "status": status,
                "courier": courier,
                "awb": awb,
                "pincode": customer.pincode,
                "items": items,
                "total": str(total),
            }
        )
        next_order_num += 1

    return orders, customers


def generate_tickets(
    orders: Sequence[dict[str, str]],
    *,
    seed: int = DEFAULT_SEED,
    reference_time: datetime = DATASET_REFERENCE_TIME,
) -> list[dict[str, str]]:
    """Generate starter-preserving tickets covering multi-open, single-open, closed, and orphan phones."""
    rng = random.Random(seed + 1)
    tickets: list[dict[str, str]] = [dict(row) for row in STARTER_TICKETS]

    # Map synthetic customers' latest orders (exclude starter phones to preserve starter scenarios).
    starter_phones = {row["customer_phone"] for row in STARTER_ORDERS}
    latest_by_phone: dict[str, dict[str, str]] = {}
    for row in orders:
        phone = row["customer_phone"]
        if phone in starter_phones:
            continue
        prev = latest_by_phone.get(phone)
        if prev is None or row["created_at"] > prev["created_at"]:
            latest_by_phone[phone] = row

    synthetic_phones = sorted(latest_by_phone.keys())
    if len(synthetic_phones) < 90:
        raise ValueError("Not enough synthetic customers to build ticket cohorts.")

    multi_open_phones = synthetic_phones[:15]
    single_open_phones = synthetic_phones[15:45]
    closed_only_phones = synthetic_phones[45:85]
    mixed_open_closed_phones = synthetic_phones[85:95]

    next_ticket_num = 503

    def _add_ticket(phone: str, base_dt: datetime, status: str, msg_key: str) -> None:
        nonlocal next_ticket_num
        available_minutes = max(0, int((reference_time - base_dt).total_seconds() // 60))
        if available_minutes == 0:
            ticket_dt = min(base_dt, reference_time)
        else:
            max_offset_minutes = min(96 * 60, available_minutes)
            min_offset_minutes = min(120, max_offset_minutes)
            offset_minutes = rng.randint(min_offset_minutes, max_offset_minutes)
            ticket_dt = base_dt + timedelta(minutes=offset_minutes)
        tickets.append(
            {
                "ticket_id": f"T{next_ticket_num}",
                "customer_phone": phone,
                "created_at": ticket_dt.replace(microsecond=0).isoformat(),
                "channel": rng.choice(VALID_TICKET_CHANNELS),
                "message": rng.choice(_TICKET_MESSAGES[msg_key]),
                "status": status,
            }
        )
        next_ticket_num += 1

    # 1. Customers with multiple open tickets (2-3 open tickets each).
    for idx, phone in enumerate(multi_open_phones):
        latest = latest_by_phone[phone]
        base_dt = datetime.fromisoformat(latest["created_at"])
        open_count = 3 if idx % 3 == 0 else 2
        for _ in range(open_count):
            _add_ticket(phone, base_dt, "open", latest["status"])

    # 2. Customers with exactly one open ticket.
    for phone in single_open_phones:
        latest = latest_by_phone[phone]
        base_dt = datetime.fromisoformat(latest["created_at"])
        _add_ticket(phone, base_dt, "open", latest["status"])

    # 3. Closed tickets (1-2 closed tickets per customer).
    for idx, phone in enumerate(closed_only_phones):
        latest = latest_by_phone[phone]
        base_dt = datetime.fromisoformat(latest["created_at"])
        closed_count = 2 if idx % 4 == 0 else 1
        for _ in range(closed_count):
            _add_ticket(phone, base_dt, "closed", latest["status"])

    # 4. Customers with 1 open + 1 closed ticket (tests filtering open vs total tickets).
    for phone in mixed_open_closed_phones:
        latest = latest_by_phone[phone]
        base_dt = datetime.fromisoformat(latest["created_at"])
        _add_ticket(phone, base_dt, "open", latest["status"])
        _add_ticket(phone, base_dt, "closed", latest["status"])

    # 5. Customers without any matching orders (both open and closed).
    orphan_phones = [
        "9899001001",
        "9899001002",
        "9899001003",
        "9899001004",
        "9899001005",
        "9899001006",
    ]
    for idx, phone in enumerate(orphan_phones):
        status = "open" if idx < 4 else "closed"
        base_dt = datetime(2026, 11, 24, 10, 0, 0) + timedelta(hours=idx * 5)
        _add_ticket(phone, base_dt, status, "missing_order")

    return tickets


def validate_datasets(
    orders: Sequence[dict[str, str]],
    tickets: Sequence[dict[str, str]],
    *,
    reference_time: datetime = DEFAULT_REFERENCE_TIME,
) -> dict[str, Any]:
    """Validate schema, starter preservation, uniqueness, timestamps, and edge cases."""
    if len(orders) < 900 or len(orders) > 1100:
        raise ValueError(f"Expected ~1,000 orders, got {len(orders)}.")

    order_by_id: dict[str, dict[str, str]] = {}
    seen_awbs: set[str] = set()
    names_by_phone: dict[str, set[str]] = {}
    delayed_shipped_count = 0
    recent_shipped_count = 0

    for row in orders:
        if tuple(row.keys()) != ORDER_HEADERS:
            raise ValueError(f"Invalid order columns: {tuple(row.keys())}")
        oid = row["order_id"]
        if oid in order_by_id:
            raise ValueError(f"Duplicate order_id: {oid}")
        order_by_id[oid] = row

        status = row["status"]
        if status not in VALID_ORDER_STATUSES:
            raise ValueError(f"Invalid order status {status!r} on {oid}")

        created_dt = datetime.fromisoformat(row["created_at"])
        if created_dt > reference_time:
            raise ValueError(
                f"Order {oid} created_at {row['created_at']} exceeds reference_time {reference_time.isoformat()}"
            )
        if status == "shipped":
            if (reference_time - created_dt) > timedelta(days=7):
                delayed_shipped_count += 1
            else:
                recent_shipped_count += 1

        awb = row["awb"]
        if awb:
            if awb in seen_awbs:
                raise ValueError(f"Duplicate non-empty AWB: {awb}")
            seen_awbs.add(awb)

        names_by_phone.setdefault(row["customer_phone"], set()).add(row["customer_name"])
        int(row["total"])

    for phone, names in names_by_phone.items():
        if len(names) != 1:
            raise ValueError(f"Inconsistent customer_name for phone {phone}: {names}")

    for starter in STARTER_ORDERS:
        actual = order_by_id.get(starter["order_id"])
        if actual != starter:
            raise ValueError(f"Starter order {starter['order_id']} altered: {actual}")

    if delayed_shipped_count == 0 or recent_shipped_count == 0:
        raise ValueError("Dataset must contain both >7d delayed and <=7d recent shipped orders.")

    ticket_by_id: dict[str, dict[str, str]] = {}
    open_counts: dict[str, int] = {}
    total_counts: dict[str, int] = {}
    closed_count = 0
    unmatched_ticket_count = 0

    for row in tickets:
        if tuple(row.keys()) != TICKET_HEADERS:
            raise ValueError(f"Invalid ticket columns: {tuple(row.keys())}")
        tid = row["ticket_id"]
        if tid in ticket_by_id:
            raise ValueError(f"Duplicate ticket_id: {tid}")
        ticket_by_id[tid] = row

        ticket_dt = datetime.fromisoformat(row["created_at"])
        if ticket_dt > reference_time:
            raise ValueError(
                f"Ticket {tid} created_at {row['created_at']} exceeds reference_time {reference_time.isoformat()}"
            )
        if row["status"] not in VALID_TICKET_STATUSES:
            raise ValueError(f"Invalid ticket status {row['status']!r} on {tid}")
        if row["channel"] not in VALID_TICKET_CHANNELS:
            raise ValueError(f"Invalid ticket channel {row['channel']!r} on {tid}")

        phone = row["customer_phone"]
        total_counts[phone] = total_counts.get(phone, 0) + 1
        if row["status"] == "open":
            open_counts[phone] = open_counts.get(phone, 0) + 1
        else:
            closed_count += 1
        if phone not in names_by_phone:
            unmatched_ticket_count += 1

    for starter in STARTER_TICKETS:
        actual = ticket_by_id.get(starter["ticket_id"])
        if actual != starter:
            raise ValueError(f"Starter ticket {starter['ticket_id']} altered: {actual}")

    multi_open_customers = sum(1 for count in open_counts.values() if count > 1)
    single_open_customers = sum(1 for count in open_counts.values() if count == 1)

    if multi_open_customers == 0 or single_open_customers == 0 or closed_count == 0 or unmatched_ticket_count == 0:
        raise ValueError("Tickets dataset is missing required edge-case cohorts.")

    return {
        "orders": len(orders),
        "tickets": len(tickets),
        "unique_customers_with_orders": len(names_by_phone),
        "delayed_shipped_orders": delayed_shipped_count,
        "recent_shipped_orders": recent_shipped_count,
        "multi_open_ticket_customers": multi_open_customers,
        "single_open_ticket_customers": single_open_customers,
        "closed_tickets": closed_count,
        "tickets_without_matching_orders": unmatched_ticket_count,
    }


def write_csv_datasets(
    orders: Sequence[dict[str, str]],
    tickets: Sequence[dict[str, str]],
    *,
    orders_path: Path = DEFAULT_ORDERS_PATH,
    tickets_path: Path = DEFAULT_TICKETS_PATH,
) -> None:
    """Write validated orders and tickets CSV files with deterministic LF line endings."""
    orders_path.parent.mkdir(parents=True, exist_ok=True)
    tickets_path.parent.mkdir(parents=True, exist_ok=True)

    with orders_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=ORDER_HEADERS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(orders)

    with tickets_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=TICKET_HEADERS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(tickets)


def generate_datasets(
    *,
    orders_path: Path = DEFAULT_ORDERS_PATH,
    tickets_path: Path = DEFAULT_TICKETS_PATH,
    total_orders: int = DEFAULT_ORDER_COUNT,
    seed: int = DEFAULT_SEED,
) -> dict[str, Any]:
    """Generate, validate, and persist reproducible Part C CSV datasets."""
    orders, _ = generate_orders(total_orders=total_orders, seed=seed)
    tickets = generate_tickets(orders, seed=seed, reference_time=DATASET_REFERENCE_TIME)
    summary = validate_datasets(orders, tickets, reference_time=DATASET_REFERENCE_TIME)
    write_csv_datasets(
        orders,
        tickets,
        orders_path=orders_path,
        tickets_path=tickets_path,
    )
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m part_c.generate_data",
        description="Generate reproducible Part C orders.csv and tickets.csv datasets.",
    )
    parser.add_argument("--orders-out", type=Path, default=DEFAULT_ORDERS_PATH)
    parser.add_argument("--tickets-out", type=Path, default=DEFAULT_TICKETS_PATH)
    parser.add_argument("--total-orders", type=int, default=DEFAULT_ORDER_COUNT)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    args = parser.parse_args(argv)

    summary = generate_datasets(
        orders_path=args.orders_out,
        tickets_path=args.tickets_out,
        total_orders=args.total_orders,
        seed=args.seed,
    )
    print(f"Generated Part C datasets: {summary}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
