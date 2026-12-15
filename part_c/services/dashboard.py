"""Read-only dashboard aggregation and serialization helpers for Part C."""

from __future__ import annotations

import sqlite3
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any

from part_c.generate_data import DATASET_REFERENCE_TIME
from part_c.services.orders import (
    DELAY_THRESHOLD_DAYS,
    OrderRecord,
    OrderSearchResult,
    is_order_delayed,
)
from part_c.services.tickets import (
    TicketSummary,
    get_open_ticket_counts_by_phone,
)


@dataclass(frozen=True)
class DashboardSummary:
    """High-level order and support-ticket counts for the support dashboard."""

    total_orders: int
    open_tickets: int
    delayed_shipped_orders: int
    customers_with_multiple_open_tickets: int


def get_dashboard_summary(
    conn: sqlite3.Connection,
    *,
    reference_time: datetime | None = None,
    delay_days: int = DELAY_THRESHOLD_DAYS,
) -> DashboardSummary:
    """Compute summary card metrics from SQLite without mutating underlying tables.

    Delayed shipped count uses ``orders.created_at`` as an age proxy because the
    dataset schema does not record a separate ``shipped_at`` timestamp.
    """
    ref_dt = reference_time or DATASET_REFERENCE_TIME

    total_orders = int(conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0])

    shipped_rows = conn.execute(
        "SELECT status, created_at FROM orders WHERE status = 'shipped'"
    ).fetchall()
    delayed_shipped_orders = sum(
        1
        for row in shipped_rows
        if is_order_delayed(
            row["status"],
            row["created_at"],
            reference_time=ref_dt,
            delay_days=delay_days,
        )
    )

    open_counts = get_open_ticket_counts_by_phone(conn)
    open_tickets = sum(open_counts.values())
    customers_with_multiple_open_tickets = sum(
        1 for count in open_counts.values() if count > 1
    )

    return DashboardSummary(
        total_orders=total_orders,
        open_tickets=open_tickets,
        delayed_shipped_orders=delayed_shipped_orders,
        customers_with_multiple_open_tickets=customers_with_multiple_open_tickets,
    )


def serialize_order(order: OrderRecord) -> dict[str, Any]:
    """Convert an ``OrderRecord`` dataclass into a JSON-serializable dictionary."""
    return asdict(order)


def serialize_search_result(result: OrderSearchResult) -> dict[str, Any]:
    """Convert an ``OrderSearchResult`` dataclass into a JSON-serializable dictionary."""
    return {
        "query": result.query,
        "matched_by": result.matched_by,
        "customer_phone": result.customer_phone,
        "customer_name": result.customer_name,
        "orders": [serialize_order(order) for order in result.orders],
        "delayed_order_count": result.delayed_order_count,
    }


def serialize_ticket_summary(summary: TicketSummary) -> dict[str, Any]:
    """Convert a ``TicketSummary`` dataclass into a JSON-serializable dictionary."""
    return {
        "ticket": asdict(summary.ticket),
        "customer_name": summary.customer_name,
        "latest_order": (
            serialize_order(summary.latest_order)
            if summary.latest_order is not None
            else None
        ),
        "open_ticket_count": summary.open_ticket_count,
        "has_multiple_open_tickets": summary.has_multiple_open_tickets,
        "has_delayed_order": summary.has_delayed_order,
        "suggested_reply": summary.suggested_reply,
    }
