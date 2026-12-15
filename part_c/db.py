"""SQLite storage, schema indexing, and CSV import for Part C support data."""

from __future__ import annotations

import csv
import sqlite3
from pathlib import Path
from typing import Any

from part_c.generate_data import (
    DEFAULT_ORDERS_PATH,
    DEFAULT_TICKETS_PATH,
    ORDER_HEADERS,
    TICKET_HEADERS,
)

DEFAULT_DB_PATH = Path("part_c/data/support.db")

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS orders (
    order_id TEXT PRIMARY KEY,
    customer_phone TEXT NOT NULL,
    customer_name TEXT NOT NULL,
    created_at TEXT NOT NULL,
    status TEXT NOT NULL,
    courier TEXT NOT NULL,
    awb TEXT NOT NULL,
    pincode TEXT NOT NULL,
    items TEXT NOT NULL,
    total INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS tickets (
    ticket_id TEXT PRIMARY KEY,
    customer_phone TEXT NOT NULL,
    created_at TEXT NOT NULL,
    channel TEXT NOT NULL,
    message TEXT NOT NULL,
    status TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_orders_phone_created
    ON orders (customer_phone, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_orders_awb
    ON orders (awb);

CREATE INDEX IF NOT EXISTS idx_orders_status_created
    ON orders (status, created_at);

CREATE INDEX IF NOT EXISTS idx_tickets_phone_status_created
    ON tickets (customer_phone, status, created_at);

CREATE INDEX IF NOT EXISTS idx_tickets_status_created
    ON tickets (status, created_at DESC, ticket_id DESC);
"""


def get_connection(db_path: str | Path = DEFAULT_DB_PATH) -> sqlite3.Connection:
    """Open a SQLite connection configured with dict-style row access."""
    target = str(db_path)
    if target != ":memory:" and not target.startswith("file:"):
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(target)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def create_schema(conn: sqlite3.Connection) -> None:
    """Create Part C tables and lookup indexes if they do not exist."""
    conn.executescript(_SCHEMA_SQL)


def _load_validated_csv_rows(
    csv_path: Path,
    expected_headers: tuple[str, ...],
) -> list[dict[str, str]]:
    if not csv_path.is_file():
        raise FileNotFoundError(f"Source CSV file not found: {csv_path}")
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        headers = tuple(reader.fieldnames or ())
        if headers != expected_headers:
            raise ValueError(
                f"Invalid CSV schema in {csv_path}: expected {expected_headers}, got {headers}."
            )
        return [dict(row) for row in reader]


def init_db(
    db_path: str | Path = DEFAULT_DB_PATH,
    *,
    orders_csv: str | Path = DEFAULT_ORDERS_PATH,
    tickets_csv: str | Path = DEFAULT_TICKETS_PATH,
    rebuild: bool = True,
) -> dict[str, int]:
    """Initialize SQLite schema/indexes and safely import source CSV datasets.

    When ``rebuild=True`` (default), CSV data is validated first and then atomically
    replaced inside a transaction so repeated initialization remains idempotent and
    CSVs stay the single source of truth.
    """
    orders_rows = _load_validated_csv_rows(Path(orders_csv), ORDER_HEADERS)
    tickets_rows = _load_validated_csv_rows(Path(tickets_csv), TICKET_HEADERS)

    order_tuples = [
        (
            row["order_id"],
            row["customer_phone"],
            row["customer_name"],
            row["created_at"],
            row["status"],
            row["courier"],
            row["awb"],
            row["pincode"],
            row["items"],
            int(row["total"]),
        )
        for row in orders_rows
    ]
    ticket_tuples = [
        (
            row["ticket_id"],
            row["customer_phone"],
            row["created_at"],
            row["channel"],
            row["message"],
            row["status"],
        )
        for row in tickets_rows
    ]

    conn = get_connection(db_path)
    try:
        create_schema(conn)
        existing_orders = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
        existing_tickets = conn.execute("SELECT COUNT(*) FROM tickets").fetchone()[0]

        if rebuild or (existing_orders == 0 and existing_tickets == 0):
            with conn:
                conn.execute("DELETE FROM tickets")
                conn.execute("DELETE FROM orders")
                conn.executemany(
                    """
                    INSERT INTO orders (
                        order_id, customer_phone, customer_name, created_at,
                        status, courier, awb, pincode, items, total
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    order_tuples,
                )
                conn.executemany(
                    """
                    INSERT INTO tickets (
                        ticket_id, customer_phone, created_at, channel, message, status
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    ticket_tuples,
                )

        order_count = int(conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0])
        ticket_count = int(conn.execute("SELECT COUNT(*) FROM tickets").fetchone()[0])
    finally:
        conn.close()

    return {"orders": order_count, "tickets": ticket_count}


def list_indexes(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Return user-created SQLite indexes for verification and diagnostics."""
    rows = conn.execute(
        """
        SELECT name, tbl_name
        FROM sqlite_master
        WHERE type = 'index' AND name NOT LIKE 'sqlite_autoindex_%'
        ORDER BY name
        """
    ).fetchall()
    return [{"name": row["name"], "table": row["tbl_name"]} for row in rows]
