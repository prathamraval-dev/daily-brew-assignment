"""Support ticket triage, latest-order linking, multi-ticket flags, and reply templates."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime

from part_c.generate_data import DATASET_REFERENCE_TIME
from part_c.services.orders import (
    DELAY_THRESHOLD_DAYS,
    OrderRecord,
    get_latest_order,
)


@dataclass(frozen=True)
class TicketRecord:
    """Raw support ticket record from SQLite."""

    ticket_id: str
    customer_phone: str
    created_at: str
    channel: str
    message: str
    status: str


@dataclass(frozen=True)
class TicketSummary:
    """Open ticket enriched with latest order, support flags, and suggested reply."""

    ticket: TicketRecord
    customer_name: str | None
    latest_order: OrderRecord | None
    open_ticket_count: int
    has_multiple_open_tickets: bool
    has_delayed_order: bool
    suggested_reply: str


def generate_suggested_reply(
    ticket: TicketRecord,
    latest_order: OrderRecord | None = None,
) -> str:
    """Build a deterministic, editable support reply from order status without inventing facts."""
    if latest_order is None:
        return (
            f"Hi, thank you for contacting Daily Brew support regarding ticket {ticket.ticket_id}. "
            "I could not find an order linked to your phone number yet. Please share your "
            "order ID or alternate phone/email so our team can assist right away."
        )

    name = latest_order.customer_name or "there"
    oid = latest_order.order_id
    items = latest_order.items
    courier = latest_order.courier.strip()
    awb = latest_order.awb.strip()

    if courier and awb:
        tracking_phrase = f" via {courier} (AWB: {awb})"
    elif courier:
        tracking_phrase = f" via {courier} (tracking AWB pending update)"
    elif awb:
        tracking_phrase = f" (AWB: {awb})"
    else:
        tracking_phrase = " (tracking details are currently unavailable)"

    if latest_order.status == "packed":
        return (
            f"Hi {name}, thank you for reaching out about order {oid} ({items}). "
            "Your order is currently packed and awaiting courier dispatch. We will share "
            "your courier and tracking AWB as soon as it ships."
        )

    if latest_order.status == "shipped":
        delay_note = (
            " Your order record is older than 7 days and remains marked shipped, "
            "so we are escalating with our courier partner for a priority delivery update."
            if latest_order.is_delayed
            else " It is currently marked as shipped and is on the way to your delivery address."
        )
        return (
            f"Hi {name}, your Daily Brew order {oid} ({items}) has been shipped"
            f"{tracking_phrase}.{delay_note}"
        )

    if latest_order.status == "delivered":
        return (
            f"Hi {name}, our records show that order {oid} ({items}) has been delivered"
            f"{tracking_phrase}. Please check with reception or household members if you "
            "haven't spotted it yet, and reply if you need further assistance."
        )

    if latest_order.status == "returned":
        return (
            f"Hi {name}, order {oid} ({items}) is currently marked as returned"
            f"{tracking_phrase}. Our support team will verify the refund status and "
            "follow up with you shortly regarding the next steps."
        )

    return (
        f"Hi {name}, thank you for contacting Daily Brew regarding order {oid}. "
        "Our support team is reviewing your request and will update you shortly."
    )


def get_open_ticket_counts_by_phone(conn: sqlite3.Connection) -> dict[str, int]:
    """Return number of ``open`` tickets per customer phone."""
    rows = conn.execute(
        """
        SELECT customer_phone, COUNT(*) AS open_count
        FROM tickets
        WHERE status = 'open'
        GROUP BY customer_phone
        """
    ).fetchall()
    return {row["customer_phone"]: int(row["open_count"]) for row in rows}


def list_open_tickets(
    conn: sqlite3.Connection,
    *,
    reference_time: datetime | None = None,
    delay_days: int = DELAY_THRESHOLD_DAYS,
) -> list[TicketSummary]:
    """Retrieve open tickets ordered newest first with latest orders, flags, and replies."""
    ref_dt = reference_time or DATASET_REFERENCE_TIME
    rows = conn.execute(
        """
        SELECT ticket_id, customer_phone, created_at, channel, message, status
        FROM tickets
        WHERE status = 'open'
        ORDER BY created_at DESC, ticket_id DESC
        """
    ).fetchall()

    open_counts = get_open_ticket_counts_by_phone(conn)
    summaries: list[TicketSummary] = []

    for row in rows:
        ticket = TicketRecord(
            ticket_id=row["ticket_id"],
            customer_phone=row["customer_phone"],
            created_at=row["created_at"],
            channel=row["channel"],
            message=row["message"],
            status=row["status"],
        )
        latest_order = get_latest_order(
            conn,
            ticket.customer_phone,
            reference_time=ref_dt,
            delay_days=delay_days,
        )
        open_count = open_counts.get(ticket.customer_phone, 1)
        suggested_reply = generate_suggested_reply(ticket, latest_order)
        summaries.append(
            TicketSummary(
                ticket=ticket,
                customer_name=latest_order.customer_name if latest_order else None,
                latest_order=latest_order,
                open_ticket_count=open_count,
                has_multiple_open_tickets=open_count > 1,
                has_delayed_order=bool(latest_order and latest_order.is_delayed),
                suggested_reply=suggested_reply,
            )
        )

    return summaries
