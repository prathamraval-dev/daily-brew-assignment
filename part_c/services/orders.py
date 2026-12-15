"""Order lookup, customer order history, and delayed shipment detection services."""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from part_c.generate_data import DATASET_REFERENCE_TIME

DELAY_THRESHOLD_DAYS = 7

_ALLOWED_PHONE_INPUT_RE = re.compile(r"^[\d\s+\-().]+$")


@dataclass(frozen=True)
class OrderRecord:
    """Single customer order record enriched with deterministic delay detection."""

    order_id: str
    customer_phone: str
    customer_name: str
    created_at: str
    status: str
    courier: str
    awb: str
    pincode: str
    items: str
    total: int
    is_delayed: bool
    age_days: int


@dataclass(frozen=True)
class OrderSearchResult:
    """Result of searching orders by customer phone, order ID, or AWB."""

    query: str
    matched_by: str | None
    customer_phone: str | None
    customer_name: str | None
    orders: tuple[OrderRecord, ...]
    delayed_order_count: int


def normalize_phone(raw_phone: Any) -> str:
    """Normalize Indian phone inputs (spaces, +91, 0-prefix, dashes) to 10 digits.

    Returns ``""`` for non-string, empty, or non-phone-formatted inputs (including
    arbitrary text or SQL injection payloads) so malformed inputs fail safely.
    """
    if not isinstance(raw_phone, str):
        return ""
    cleaned = raw_phone.strip()
    if not cleaned or not _ALLOWED_PHONE_INPUT_RE.match(cleaned):
        return ""

    digits = "".join(ch for ch in cleaned if ch.isdigit())
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]

    return digits if len(digits) == 10 else ""


def is_order_delayed(
    status: str,
    created_at: str,
    *,
    reference_time: datetime | None = None,
    delay_days: int = DELAY_THRESHOLD_DAYS,
) -> bool:
    """Flag orders still marked ``shipped`` strictly more than ``delay_days`` days old.

    Uses ``created_at`` as the age proxy because the CSV/SQLite schema does not
    provide a ``shipped_at`` timestamp; this flags old shipped records rather than
    measuring confirmed courier transit duration.
    """
    if status != "shipped":
        return False
    ref_dt = reference_time or DATASET_REFERENCE_TIME
    created_dt = datetime.fromisoformat(created_at)
    return (ref_dt - created_dt) > timedelta(days=delay_days)


def _row_to_order_record(
    row: sqlite3.Row,
    *,
    reference_time: datetime,
    delay_days: int = DELAY_THRESHOLD_DAYS,
) -> OrderRecord:
    created_dt = datetime.fromisoformat(row["created_at"])
    age_days = max(0, (reference_time - created_dt).days)
    delayed = is_order_delayed(
        row["status"],
        row["created_at"],
        reference_time=reference_time,
        delay_days=delay_days,
    )
    return OrderRecord(
        order_id=row["order_id"],
        customer_phone=row["customer_phone"],
        customer_name=row["customer_name"],
        created_at=row["created_at"],
        status=row["status"],
        courier=row["courier"],
        awb=row["awb"],
        pincode=row["pincode"],
        items=row["items"],
        total=int(row["total"]),
        is_delayed=delayed,
        age_days=age_days,
    )


def get_customer_orders(
    conn: sqlite3.Connection,
    customer_phone: str,
    *,
    reference_time: datetime | None = None,
    delay_days: int = DELAY_THRESHOLD_DAYS,
) -> list[OrderRecord]:
    """Return all orders for a customer phone, sorted newest first."""
    normalized = normalize_phone(customer_phone)
    if not normalized:
        return []
    ref_dt = reference_time or DATASET_REFERENCE_TIME
    rows = conn.execute(
        """
        SELECT
            order_id, customer_phone, customer_name, created_at,
            status, courier, awb, pincode, items, total
        FROM orders
        WHERE customer_phone = ?
        ORDER BY created_at DESC, order_id DESC
        """,
        (normalized,),
    ).fetchall()
    return [
        _row_to_order_record(row, reference_time=ref_dt, delay_days=delay_days)
        for row in rows
    ]


def get_latest_order(
    conn: sqlite3.Connection,
    customer_phone: str,
    *,
    reference_time: datetime | None = None,
    delay_days: int = DELAY_THRESHOLD_DAYS,
) -> OrderRecord | None:
    """Return the most recent order for a customer phone, or ``None``."""
    normalized = normalize_phone(customer_phone)
    if not normalized:
        return None
    ref_dt = reference_time or DATASET_REFERENCE_TIME
    row = conn.execute(
        """
        SELECT
            order_id, customer_phone, customer_name, created_at,
            status, courier, awb, pincode, items, total
        FROM orders
        WHERE customer_phone = ?
        ORDER BY created_at DESC, order_id DESC
        LIMIT 1
        """,
        (normalized,),
    ).fetchone()
    if row is None:
        return None
    return _row_to_order_record(row, reference_time=ref_dt, delay_days=delay_days)


def search_orders(
    conn: sqlite3.Connection,
    query: Any,
    *,
    reference_time: datetime | None = None,
    delay_days: int = DELAY_THRESHOLD_DAYS,
) -> OrderSearchResult:
    """Search by order ID, AWB, or phone and return all customer orders newest first."""
    if not isinstance(query, str) or not query.strip():
        return OrderSearchResult(
            query="" if query is None else str(query),
            matched_by=None,
            customer_phone=None,
            customer_name=None,
            orders=(),
            delayed_order_count=0,
        )

    cleaned = query.strip()
    upper_cleaned = cleaned.upper()
    ref_dt = reference_time or DATASET_REFERENCE_TIME

    matched_by: str | None = None
    resolved_phone: str | None = None

    order_row = conn.execute(
        "SELECT customer_phone FROM orders WHERE order_id = ? LIMIT 1",
        (upper_cleaned,),
    ).fetchone()
    if order_row is not None:
        matched_by = "order_id"
        resolved_phone = order_row["customer_phone"]

    if resolved_phone is None:
        awb_row = conn.execute(
            "SELECT customer_phone FROM orders WHERE awb = ? AND awb != '' LIMIT 1",
            (upper_cleaned,),
        ).fetchone()
        if awb_row is not None:
            matched_by = "awb"
            resolved_phone = awb_row["customer_phone"]

    if resolved_phone is None:
        phone_candidate = normalize_phone(cleaned)
        if phone_candidate:
            phone_row = conn.execute(
                "SELECT customer_phone FROM orders WHERE customer_phone = ? LIMIT 1",
                (phone_candidate,),
            ).fetchone()
            if phone_row is not None:
                matched_by = "customer_phone"
                resolved_phone = phone_row["customer_phone"]

    if resolved_phone is None:
        return OrderSearchResult(
            query=cleaned,
            matched_by=None,
            customer_phone=None,
            customer_name=None,
            orders=(),
            delayed_order_count=0,
        )

    orders = tuple(
        get_customer_orders(
            conn,
            resolved_phone,
            reference_time=ref_dt,
            delay_days=delay_days,
        )
    )
    customer_name = orders[0].customer_name if orders else None
    delayed_count = sum(1 for order in orders if order.is_delayed)
    return OrderSearchResult(
        query=cleaned,
        matched_by=matched_by,
        customer_phone=resolved_phone,
        customer_name=customer_name,
        orders=orders,
        delayed_order_count=delayed_count,
    )
