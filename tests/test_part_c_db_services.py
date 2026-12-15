"""Offline tests for Part C Phase 2.2 SQLite storage and domain services."""

from __future__ import annotations

import csv
from datetime import datetime, timedelta
from pathlib import Path
import sqlite3
import subprocess

import pytest

from part_c.db import create_schema, get_connection, init_db, list_indexes
from part_c.generate_data import DATASET_REFERENCE_TIME
from part_c.services.orders import (
    DELAY_THRESHOLD_DAYS,
    OrderRecord,
    get_customer_orders,
    get_latest_order,
    is_order_delayed,
    normalize_phone,
    search_orders,
)
from part_c.services.tickets import (
    TicketRecord,
    generate_suggested_reply,
    get_open_ticket_counts_by_phone,
    list_open_tickets,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
ORDERS_CSV = REPO_ROOT / "part_c" / "data" / "orders.csv"
TICKETS_CSV = REPO_ROOT / "part_c" / "data" / "tickets.csv"

REQUIRED_INDEXES = {
    "idx_orders_phone_created": "orders",
    "idx_orders_awb": "orders",
    "idx_orders_status_created": "orders",
    "idx_tickets_phone_status_created": "tickets",
    "idx_tickets_status_created": "tickets",
}


@pytest.fixture()
def seeded_db_path(tmp_path: Path) -> Path:
    """Initialize a temporary SQLite database from the canonical CSV datasets."""
    db_path = tmp_path / "support.db"
    counts = init_db(
        db_path,
        orders_csv=ORDERS_CSV,
        tickets_csv=TICKETS_CSV,
        rebuild=True,
    )
    assert counts == {"orders": 1000, "tickets": 143}
    return db_path


def _make_order(
    *,
    order_id: str = "DB99001",
    customer_phone: str = "9876500099",
    customer_name: str = "Test Customer",
    created_at: str = "2026-12-10T10:00:00",
    status: str = "shipped",
    courier: str = "Delhivery",
    awb: str = "DL999001",
    pincode: str = "560001",
    items: str = "Classic Cold Brew x1",
    total: int = 349,
    is_delayed: bool = False,
    age_days: float = 5.0,
) -> OrderRecord:
    """Build an OrderRecord fixture for deterministic unit tests."""
    return OrderRecord(
        order_id=order_id,
        customer_phone=customer_phone,
        customer_name=customer_name,
        created_at=created_at,
        status=status,
        courier=courier,
        awb=awb,
        pincode=pincode,
        items=items,
        total=total,
        is_delayed=is_delayed,
        age_days=age_days,
    )


def _make_ticket(
    *,
    ticket_id: str = "T999",
    customer_phone: str = "9876500099",
    created_at: str = "2026-12-12T10:00:00",
    channel: str = "email",
    message: str = "Where is my order?",
    status: str = "open",
) -> TicketRecord:
    """Build a TicketRecord fixture for deterministic unit tests."""
    return TicketRecord(
        ticket_id=ticket_id,
        customer_phone=customer_phone,
        created_at=created_at,
        channel=channel,
        message=message,
        status=status,
    )


def test_init_db_imports_csvs_and_preserves_starter_records(
    seeded_db_path: Path,
) -> None:
    """Verify full CSV import and exact preservation of starter records."""
    with get_connection(seeded_db_path) as conn:
        order_count = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
        ticket_count = conn.execute("SELECT COUNT(*) FROM tickets").fetchone()[0]
        assert order_count == 1000
        assert ticket_count == 143

        starter_orders = {
            row["order_id"]: dict(row)
            for row in conn.execute(
                "SELECT * FROM orders WHERE order_id IN ('DB10231', 'DB10232', 'DB10233', 'DB10234')"
            ).fetchall()
        }
        assert set(starter_orders) == {"DB10231", "DB10232", "DB10233", "DB10234"}
        assert starter_orders["DB10231"]["customer_phone"] == "9876500011"
        assert starter_orders["DB10231"]["customer_name"] == "Asha R"
        assert starter_orders["DB10231"]["status"] == "shipped"
        assert starter_orders["DB10231"]["awb"] == "DL883201"
        assert starter_orders["DB10232"]["status"] == "delivered"
        assert starter_orders["DB10233"]["status"] == "packed"
        assert starter_orders["DB10233"]["courier"] == ""
        assert starter_orders["DB10233"]["awb"] == ""
        assert starter_orders["DB10234"]["status"] == "returned"

        starter_tickets = {
            row["ticket_id"]: dict(row)
            for row in conn.execute(
                "SELECT * FROM tickets WHERE ticket_id IN ('T501', 'T502')"
            ).fetchall()
        }
        assert set(starter_tickets) == {"T501", "T502"}
        assert starter_tickets["T501"]["customer_phone"] == "9876500011"
        assert starter_tickets["T501"]["status"] == "open"
        assert starter_tickets["T502"]["customer_phone"] == "9876500033"
        assert starter_tickets["T502"]["status"] == "open"


def test_init_db_is_idempotent_across_repeated_calls(tmp_path: Path) -> None:
    """Verify repeated init_db calls with rebuild=True and rebuild=False stay clean."""
    db_path = tmp_path / "idempotent.db"

    first = init_db(db_path, orders_csv=ORDERS_CSV, tickets_csv=TICKETS_CSV, rebuild=True)
    second = init_db(db_path, orders_csv=ORDERS_CSV, tickets_csv=TICKETS_CSV, rebuild=True)
    third = init_db(db_path, orders_csv=ORDERS_CSV, tickets_csv=TICKETS_CSV, rebuild=False)

    assert first == {"orders": 1000, "tickets": 143}
    assert second == {"orders": 1000, "tickets": 143}
    assert third == {"orders": 1000, "tickets": 143}

    with get_connection(db_path) as conn:
        assert conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 1000
        assert conn.execute("SELECT COUNT(*) FROM tickets").fetchone()[0] == 143


def test_init_db_rejects_missing_or_invalid_csv_schema(tmp_path: Path) -> None:
    """Verify missing files or mismatched CSV headers fail before altering DB."""
    db_path = tmp_path / "invalid.db"
    missing_csv = tmp_path / "missing.csv"
    with pytest.raises(FileNotFoundError):
        init_db(db_path, orders_csv=missing_csv, tickets_csv=TICKETS_CSV)

    bad_orders_csv = tmp_path / "bad_orders.csv"
    with bad_orders_csv.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["order_id", "customer_phone"])
        writer.writerow(["DB1", "9876500011"])

    with pytest.raises(ValueError):
        init_db(db_path, orders_csv=bad_orders_csv, tickets_csv=TICKETS_CSV)


def test_init_db_rolls_back_transaction_when_insert_fails(tmp_path: Path) -> None:
    """Verify failed CSV insertion rolls back DELETE/INSERT so prior data stays intact."""
    db_path = tmp_path / "rollback.db"
    initial = init_db(db_path, orders_csv=ORDERS_CSV, tickets_csv=TICKETS_CSV, rebuild=True)
    assert initial == {"orders": 1000, "tickets": 143}

    broken_tickets_csv = tmp_path / "duplicate_ticket.csv"
    with TICKETS_CSV.open("r", encoding="utf-8", newline="") as src:
        rows = list(csv.reader(src))
    # Keep valid header and append a duplicate ticket_id row so failure happens DURING insertion
    rows.append(rows[1])
    with broken_tickets_csv.open("w", encoding="utf-8", newline="") as dst:
        csv.writer(dst).writerows(rows)

    with pytest.raises(sqlite3.IntegrityError):
        init_db(db_path, orders_csv=ORDERS_CSV, tickets_csv=broken_tickets_csv, rebuild=True)

    with get_connection(db_path) as conn:
        assert conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 1000
        assert conn.execute("SELECT COUNT(*) FROM tickets").fetchone()[0] == 143
        starter_order = conn.execute(
            "SELECT customer_name, status FROM orders WHERE order_id = ?",
            ("DB10231",),
        ).fetchone()
        starter_ticket = conn.execute(
            "SELECT customer_phone, status FROM tickets WHERE ticket_id = ?",
            ("T501",),
        ).fetchone()
        assert starter_order is not None and starter_order["customer_name"] == "Asha R"
        assert starter_ticket is not None and starter_ticket["status"] == "open"


def test_required_indexes_exist_and_are_used_by_query_plans(
    seeded_db_path: Path,
) -> None:
    """Verify all required indexes exist and SQLite uses indexes for lookups."""
    with get_connection(seeded_db_path) as conn:
        indexes = {entry["name"]: entry["table"] for entry in list_indexes(conn)}
        for index_name, table_name in REQUIRED_INDEXES.items():
            assert indexes.get(index_name) == table_name

        phone_plan = " ".join(
            str(row["detail"])
            for row in conn.execute(
                "EXPLAIN QUERY PLAN SELECT * FROM orders WHERE customer_phone = ? ORDER BY created_at DESC",
                ("9876500011",),
            ).fetchall()
        )
        assert "idx_orders_phone_created" in phone_plan

        awb_plan = " ".join(
            str(row["detail"])
            for row in conn.execute(
                "EXPLAIN QUERY PLAN SELECT * FROM orders WHERE awb = ? AND awb != ''",
                ("DL883201",),
            ).fetchall()
        )
        assert "idx_orders_awb" in awb_plan

        order_id_plan = " ".join(
            str(row["detail"])
            for row in conn.execute(
                "EXPLAIN QUERY PLAN SELECT * FROM orders WHERE order_id = ?",
                ("DB10231",),
            ).fetchall()
        )
        assert "PRIMARY KEY" in order_id_plan or "INDEX" in order_id_plan

        ticket_plan = " ".join(
            str(row["detail"])
            for row in conn.execute(
                """
                EXPLAIN QUERY PLAN
                SELECT ticket_id, customer_phone, created_at, channel, message, status
                FROM tickets
                WHERE status = 'open'
                ORDER BY created_at DESC, ticket_id DESC
                """
            ).fetchall()
        )
        assert "idx_tickets_status_created" in ticket_plan
        assert "TEMP B-TREE" not in ticket_plan


def test_search_by_phone_order_id_and_awb_returns_all_customer_orders_newest_first(
    seeded_db_path: Path,
) -> None:
    """Verify phone, order ID, and AWB searches resolve customer and sort newest first."""
    with get_connection(seeded_db_path) as conn:
        by_phone = search_orders(conn, "9876500011", reference_time=DATASET_REFERENCE_TIME)
        by_order_id = search_orders(conn, "db10231", reference_time=DATASET_REFERENCE_TIME)
        by_awb = search_orders(conn, "dl883201", reference_time=DATASET_REFERENCE_TIME)

    assert by_phone.matched_by == "customer_phone"
    assert by_order_id.matched_by == "order_id"
    assert by_awb.matched_by == "awb"

    for result in (by_phone, by_order_id, by_awb):
        assert result.customer_phone == "9876500011"
        assert result.customer_name == "Asha R"
        order_ids = [order.order_id for order in result.orders]
        assert "DB10233" in order_ids
        assert "DB10231" in order_ids
        timestamps = [order.created_at for order in result.orders]
        assert timestamps == sorted(timestamps, reverse=True)
        assert order_ids.index("DB10233") < order_ids.index("DB10231")


@pytest.mark.parametrize(
    "raw_phone",
    [
        "9876500011",
        "+91 9876500011",
        "+91-98765-00011",
        "91 98765 00011",
        "09876500011",
        "(98765) 00011",
        "  +91  98765 00011  ",
    ],
)
def test_phone_normalization_variants_match_customer(
    seeded_db_path: Path,
    raw_phone: str,
) -> None:
    """Verify common Indian phone formatting variants normalize and search cleanly."""
    assert normalize_phone(raw_phone) == "9876500011"
    with get_connection(seeded_db_path) as conn:
        result = search_orders(conn, raw_phone, reference_time=DATASET_REFERENCE_TIME)
    assert result.matched_by == "customer_phone"
    assert result.customer_phone == "9876500011"
    assert len(result.orders) >= 2


@pytest.mark.parametrize(
    "bad_query",
    [
        "",
        "   ",
        None,
        12345,
        "DB999999",
        "AWB-DOES-NOT-EXIST",
        "9999999999",
        "abc123!@#",
    ],
)
def test_empty_invalid_and_unmatched_searches_return_empty_result(
    seeded_db_path: Path,
    bad_query: object,
) -> None:
    """Verify empty, invalid, and unmatched search inputs return safe empty results."""
    with get_connection(seeded_db_path) as conn:
        result = search_orders(conn, bad_query, reference_time=DATASET_REFERENCE_TIME)
    assert result.matched_by is None
    assert result.orders == ()
    assert result.customer_phone is None
    assert result.customer_name is None
    assert result.delayed_order_count == 0


@pytest.mark.parametrize(
    "payload",
    [
        "' OR '1'='1",
        "9876500011' OR '1'='1",
        "DB10231'; DROP TABLE orders; --",
        "DL883201' UNION SELECT * FROM tickets --",
    ],
)
def test_sql_injection_inputs_do_not_bypass_lookup_or_mutate_db(
    seeded_db_path: Path,
    payload: str,
) -> None:
    """Verify parameterized SQL queries reject injection strings safely."""
    with get_connection(seeded_db_path) as conn:
        result = search_orders(conn, payload, reference_time=DATASET_REFERENCE_TIME)
        assert result.matched_by is None
        assert result.orders == ()
        assert conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 1000


def test_delayed_shipment_boundary_requires_strictly_more_than_7_days() -> None:
    """Verify delayed shipment detection uses > 7 days and shipped status only."""
    ref = datetime(2026, 12, 15, 18, 0, 0)
    exactly_7_days = (ref - timedelta(days=DELAY_THRESHOLD_DAYS)).isoformat()
    over_7_days_1s = (ref - timedelta(days=DELAY_THRESHOLD_DAYS, seconds=1)).isoformat()
    under_7_days = (ref - timedelta(days=6, hours=23)).isoformat()

    assert not is_order_delayed("shipped", exactly_7_days, reference_time=ref)
    assert is_order_delayed("shipped", over_7_days_1s, reference_time=ref)
    assert not is_order_delayed("shipped", under_7_days, reference_time=ref)

    for non_shipped_status in ("packed", "delivered", "returned"):
        assert not is_order_delayed(
            non_shipped_status,
            over_7_days_1s,
            reference_time=ref,
        )


def test_open_tickets_associate_latest_order_detect_multi_open_and_handle_orphans(
    seeded_db_path: Path,
) -> None:
    """Verify open tickets link latest order, flag >1 open tickets, and handle orphans."""
    with get_connection(seeded_db_path) as conn:
        counts = get_open_ticket_counts_by_phone(conn)
        summaries = list_open_tickets(conn, reference_time=DATASET_REFERENCE_TIME)

    summary_by_id = {summary.ticket.ticket_id: summary for summary in summaries}
    assert all(summary.ticket.status == "open" for summary in summaries)
    assert len(summaries) == 81

    # Closed tickets must not appear in list_open_tickets
    assert all(count >= 1 for count in counts.values())

    # Starter ticket T501 belongs to Asha R (9876500011); latest order must be DB10233, not DB10231
    t501 = summary_by_id["T501"]
    assert t501.latest_order is not None
    assert t501.latest_order.order_id == "DB10233"
    assert t501.customer_name == "Asha R"
    assert t501.open_ticket_count == counts["9876500011"]

    # Starter ticket T502 belongs to Meera S (9876500033) with returned order DB10234
    t502 = summary_by_id["T502"]
    assert t502.latest_order is not None
    assert t502.latest_order.order_id == "DB10234"
    assert t502.latest_order.status == "returned"
    assert t502.customer_name == "Meera S"

    # Multi-open ticket detection must only flag customers with > 1 open ticket
    multi_open_phones = {phone for phone, count in counts.items() if count > 1}
    single_open_phones = {phone for phone, count in counts.items() if count == 1}
    assert len(multi_open_phones) == 15
    assert len(single_open_phones) == 46

    for summary in summaries:
        expected_multi = summary.ticket.customer_phone in multi_open_phones
        assert summary.has_multiple_open_tickets is expected_multi

    # Open tickets without matching orders must still load gracefully
    orphans = [summary for summary in summaries if summary.latest_order is None]
    assert len(orphans) >= 4
    for orphan in orphans:
        assert orphan.customer_name is None
        assert orphan.has_delayed_order is False
        assert orphan.suggested_reply


def test_customer_with_one_open_and_one_closed_ticket_is_not_flagged_multi_open(
    tmp_path: Path,
) -> None:
    """Verify closed tickets do not count toward multiple-open-ticket flags."""
    db_path = tmp_path / "mixed_tickets.db"
    with get_connection(db_path) as conn:
        create_schema(conn)
        conn.execute(
            """
            INSERT INTO orders (
                order_id, customer_phone, customer_name, created_at, status,
                courier, awb, pincode, items, total
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "DB77001",
                "9876599999",
                "Mixed Ticket User",
                "2026-12-01T10:00:00",
                "shipped",
                "Bluedart",
                "BD77001",
                "560001",
                "Classic Cold Brew x1",
                399,
            ),
        )
        conn.executemany(
            """
            INSERT INTO tickets (
                ticket_id, customer_phone, created_at, channel, message, status
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            [
                ("T901", "9876599999", "2026-12-10T10:00:00", "email", "Open query", "open"),
                ("T902", "9876599999", "2026-12-09T10:00:00", "chat", "Old query", "closed"),
            ],
        )
        conn.commit()

        summaries = list_open_tickets(conn, reference_time=DATASET_REFERENCE_TIME)
        assert len(summaries) == 1
        assert summaries[0].ticket.ticket_id == "T901"
        assert summaries[0].open_ticket_count == 1
        assert summaries[0].has_multiple_open_tickets is False
        assert summaries[0].has_delayed_order is True
        assert get_latest_order(conn, "9876599999", reference_time=DATASET_REFERENCE_TIME) is not None
        assert len(get_customer_orders(conn, "9876599999", reference_time=DATASET_REFERENCE_TIME)) == 1


def test_suggested_replies_cover_all_statuses_and_missing_fields() -> None:
    """Verify deterministic suggested replies across all statuses and edge cases."""
    ticket = _make_ticket()

    packed_reply = generate_suggested_reply(
        ticket,
        _make_order(status="packed", courier="", awb="", is_delayed=False),
    )
    assert "DB99001" in packed_reply
    assert "packed" in packed_reply.lower()
    assert "dispatch" in packed_reply.lower()

    shipped_reply = generate_suggested_reply(
        ticket,
        _make_order(status="shipped", courier="Delhivery", awb="DL999001", is_delayed=False),
    )
    assert "DB99001" in shipped_reply
    assert "Delhivery" in shipped_reply
    assert "DL999001" in shipped_reply

    delayed_shipped_reply = generate_suggested_reply(
        ticket,
        _make_order(status="shipped", courier="Bluedart", awb="BD123456", is_delayed=True),
    )
    assert "Bluedart" in delayed_shipped_reply
    assert "BD123456" in delayed_shipped_reply
    assert "older than 7 days" in delayed_shipped_reply.lower()
    assert "remains marked shipped" in delayed_shipped_reply.lower()
    assert "in transit" not in delayed_shipped_reply.lower()

    shipped_missing_tracking = generate_suggested_reply(
        ticket,
        _make_order(status="shipped", courier="", awb="", is_delayed=False),
    )
    assert "DB99001" in shipped_missing_tracking
    assert "shipped" in shipped_missing_tracking.lower()
    assert "unavailable" in shipped_missing_tracking.lower() or "follow" in shipped_missing_tracking.lower()

    delivered_reply = generate_suggested_reply(
        ticket,
        _make_order(status="delivered", courier="Xpressbees", awb="XB555001", is_delayed=False),
    )
    assert "DB99001" in delivered_reply
    assert "delivered" in delivered_reply.lower()
    assert "XB555001" in delivered_reply

    returned_reply = generate_suggested_reply(
        ticket,
        _make_order(status="returned", courier="Delhivery", awb="DL888001", is_delayed=False),
    )
    assert "DB99001" in returned_reply
    assert "returned" in returned_reply.lower()
    assert "verify the refund status" in returned_reply.lower()
    assert "no refund" not in returned_reply.lower()
    assert "refund has been processed" not in returned_reply.lower()
    assert "refund was processed" not in returned_reply.lower()

    no_order_reply = generate_suggested_reply(ticket, None)
    assert "could not find" in no_order_reply.lower() or "order id" in no_order_reply.lower()

    for reply in (
        packed_reply,
        shipped_reply,
        delayed_shipped_reply,
        shipped_missing_tracking,
        delivered_reply,
        no_order_reply,
    ):
        assert "refund" not in reply.lower()


def test_runtime_sqlite_database_paths_are_gitignored() -> None:
    """Verify runtime SQLite files under part_c/data/ are ignored by Git."""
    proc = subprocess.run(
        ["git", "check-ignore", "part_c/data/support.db", "part_c/data/support.sqlite3"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0
    ignored = {line.strip() for line in proc.stdout.splitlines() if line.strip()}
    assert "part_c/data/support.db" in ignored
    assert "part_c/data/support.sqlite3" in ignored
