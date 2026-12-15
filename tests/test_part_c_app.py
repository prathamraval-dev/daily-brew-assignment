"""Offline tests for the Part C Phase 2.3 Flask support dashboard and routes."""

from __future__ import annotations

import html
from pathlib import Path
import re

from markupsafe import escape as jinja_escape
import pytest

from part_c.app import MAX_SEARCH_QUERY_LENGTH, create_app
from part_c.db import create_schema, get_connection, init_db
from part_c.generate_data import DATASET_REFERENCE_TIME

REPO_ROOT = Path(__file__).resolve().parents[1]
ORDERS_CSV = REPO_ROOT / "part_c" / "data" / "orders.csv"
TICKETS_CSV = REPO_ROOT / "part_c" / "data" / "tickets.csv"
JS_PATH = REPO_ROOT / "part_c" / "static" / "js" / "app.js"


@pytest.fixture()
def isolated_app(tmp_path: Path):
    """Create a Flask test app backed by an isolated temporary SQLite database."""
    db_path = tmp_path / "support_test.db"
    app = create_app(
        {
            "TESTING": True,
            "DB_PATH": str(db_path),
            "ORDERS_CSV": str(ORDERS_CSV),
            "TICKETS_CSV": str(TICKETS_CSV),
            "REFERENCE_TIME": DATASET_REFERENCE_TIME,
        }
    )
    return app, db_path


def test_app_startup_initializes_isolated_temp_database(tmp_path: Path) -> None:
    """Verify create_app initializes a temporary SQLite DB from CSV without touching repo DB."""
    repo_db = REPO_ROOT / "part_c" / "data" / "support.db"
    before_stat = repo_db.stat() if repo_db.exists() else None

    db_path = tmp_path / "isolated_startup.db"
    app = create_app(
        {
            "TESTING": True,
            "DB_PATH": str(db_path),
            "ORDERS_CSV": str(ORDERS_CSV),
            "TICKETS_CSV": str(TICKETS_CSV),
            "REFERENCE_TIME": DATASET_REFERENCE_TIME,
        }
    )

    assert db_path.is_file()
    if before_stat is None:
        assert not repo_db.exists()
    else:
        assert repo_db.exists()
        after_stat = repo_db.stat()
        assert (after_stat.st_mtime_ns, after_stat.st_size) == (
            before_stat.st_mtime_ns,
            before_stat.st_size,
        )

    conn = get_connection(db_path)
    try:
        assert conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 1000
        assert conn.execute("SELECT COUNT(*) FROM tickets").fetchone()[0] == 143
    finally:
        conn.close()
    assert app.config["DB_PATH"] == str(db_path)


def test_dashboard_loads_with_summary_counts_and_security_headers(isolated_app) -> None:
    """Verify dashboard renders summary cards, empty search prompt, and security headers."""
    app, _ = isolated_app
    client = app.test_client()

    response = client.get("/")
    assert response.status_code == 200
    body = response.get_data(as_text=True)

    assert "Daily Brew Internal" in body
    assert "Order Tracking &amp; Ticket Triage" in body
    assert "Enter a customer phone number, order ID, or AWB above" in body

    assert re.search(r"Total Orders</p>\s*<p class=\"summary-value\">1000</p>", body)
    assert re.search(r"Open Tickets</p>\s*<p class=\"summary-value\">81</p>", body)
    assert re.search(
        r"Delayed Shipped Orders</p>\s*<p class=\"summary-value\">252</p>", body
    )
    assert re.search(
        r"Customers w/ Multiple Open Tickets</p>\s*<p class=\"summary-value\">15</p>",
        body,
    )

    assert response.headers.get("X-Content-Type-Options") == "nosniff"
    assert response.headers.get("X-Frame-Options") == "SAMEORIGIN"
    assert "default-src 'self'" in (response.headers.get("Content-Security-Policy") or "")

    tickets_api = client.get("/api/tickets")
    assert tickets_api.status_code == 200
    payload = tickets_api.get_json()
    assert payload["summary"] == {
        "total_orders": 1000,
        "open_tickets": 81,
        "delayed_shipped_orders": 252,
        "customers_with_multiple_open_tickets": 15,
    }
    assert len(payload["tickets"]) == 81


@pytest.mark.parametrize(
    ("query", "expected_matched_by"),
    [
        ("9876500011", "customer_phone"),
        ("+91 98765-00011", "customer_phone"),
        ("DB10231", "order_id"),
        ("dl883201", "awb"),
    ],
)
def test_search_by_phone_order_id_and_awb_renders_full_history_newest_first(
    isolated_app,
    query: str,
    expected_matched_by: str,
) -> None:
    """Verify phone, order ID, and AWB searches show full customer history newest first."""
    app, _ = isolated_app
    client = app.test_client()

    html_resp = client.get("/", query_string={"q": query})
    assert html_resp.status_code == 200
    body = html_resp.get_data(as_text=True)

    assert "Asha R" in body
    assert f"Matched by {expected_matched_by}" in body
    table_section = body[body.index('<table class="orders-table">') :]
    assert "DB10233" in table_section
    assert "DB10231" in table_section
    assert table_section.index("DB10233") < table_section.index("DB10231")
    assert "Delhivery" in table_section
    assert "DL883201" in table_section
    assert "Not assigned" in table_section  # DB10233 packed order has empty courier/AWB

    api_resp = client.get("/api/search", query_string={"q": query})
    assert api_resp.status_code == 200
    data = api_resp.get_json()
    assert data["matched_by"] == expected_matched_by
    assert data["customer_phone"] == "9876500011"
    order_ids = [item["order_id"] for item in data["orders"]]
    assert order_ids.index("DB10233") < order_ids.index("DB10231")


def test_search_no_results_and_invalid_input_states(isolated_app) -> None:
    """Verify no-results, overly long, control-char, and invalid HTTP method responses."""
    app, _ = isolated_app
    client = app.test_client()

    no_match = client.get("/", query_string={"q": "DB999999"})
    assert no_match.status_code == 200
    assert "No matching orders found" in no_match.get_data(as_text=True)

    too_long = "A" * (MAX_SEARCH_QUERY_LENGTH + 1)
    bad_html = client.get("/", query_string={"q": too_long})
    assert bad_html.status_code == 200
    assert "100 characters or fewer" in bad_html.get_data(as_text=True)

    bad_api = client.get("/api/search", query_string={"q": too_long})
    assert bad_api.status_code == 400
    assert "100 characters or fewer" in bad_api.get_json()["error"]

    ctrl_api = client.get("/api/search", query_string={"q": "DB10231\x00"})
    assert ctrl_api.status_code == 400
    assert "control characters" in ctrl_api.get_json()["error"]

    wrong_method = client.post("/api/search", data={"q": "DB10231"})
    assert wrong_method.status_code == 405
    assert wrong_method.get_json()["error"] == "Method not allowed."


def test_open_tickets_editable_replies_copy_buttons_and_warnings(isolated_app) -> None:
    """Verify open tickets render editable reply drafts, copy buttons, and triage flags."""
    app, _ = isolated_app
    client = app.test_client()

    body = client.get("/").get_data(as_text=True)

    assert "T501" in body
    assert "T502" in body
    assert "Multiple Open Tickets" in body
    assert "Delayed Shipped (&gt;7d created_at)" in body
    assert 'id="reply-T501"' in body
    assert '<textarea' in body
    assert 'data-target="reply-T501"' in body
    assert "Copy Reply" in body
    assert "Draft only for support staff" in body
    assert "No automatic email or WhatsApp message is sent." in body
    assert "verify the refund status" in body
    assert "No matching order record was found" in body

    multi_filtered = client.get("/", query_string={"filter": "multi_open"}).get_data(
        as_text=True
    )
    assert "Multiple Open Tickets" in multi_filtered

    delayed_filtered = client.get("/", query_string={"filter": "delayed"}).get_data(
        as_text=True
    )
    assert "Delayed Shipped (&gt;7d created_at)" in delayed_filtered


def test_xss_payloads_in_customer_data_and_query_are_escaped(tmp_path: Path) -> None:
    """Verify HTML/JS payloads in customer names, messages, and queries are safely escaped."""
    db_path = tmp_path / "xss_test.db"
    xss_name = "<script>alert('xss-name')</script>"
    xss_msg = "<img src=x onerror=alert('xss-msg')>"
    xss_items = "<b>Cold Brew</b><svg onload=alert(1)>"
    xss_query = "<script>alert('xss-query')</script>"

    conn = get_connection(db_path)
    try:
        create_schema(conn)
        conn.execute(
            """
            INSERT INTO orders (
                order_id, customer_phone, customer_name, created_at, status,
                courier, awb, pincode, items, total
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "DB88001",
                "9876512345",
                xss_name,
                "2026-12-01T10:00:00",
                "shipped",
                "Delhivery",
                "DL88001",
                "560001",
                xss_items,
                499,
            ),
        )
        conn.execute(
            """
            INSERT INTO tickets (
                ticket_id, customer_phone, created_at, channel, message, status
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                "T881",
                "9876512345",
                "2026-12-12T10:00:00",
                "email",
                xss_msg,
                "open",
            ),
        )
        conn.commit()
    finally:
        conn.close()

    app = create_app(
        {
            "TESTING": True,
            "DB_PATH": str(db_path),
            "ORDERS_CSV": str(ORDERS_CSV),
            "TICKETS_CSV": str(TICKETS_CSV),
            "REFERENCE_TIME": DATASET_REFERENCE_TIME,
            "AUTO_INIT_DB": False,
        }
    )
    client = app.test_client()

    body = client.get("/", query_string={"q": "9876512345"}).get_data(as_text=True)
    assert xss_name not in body
    assert xss_msg not in body
    assert xss_items not in body
    assert str(jinja_escape(xss_name)) in body
    assert str(jinja_escape(xss_msg)) in body
    assert str(jinja_escape(xss_items)) in body

    query_body = client.get("/", query_string={"q": xss_query}).get_data(as_text=True)
    assert xss_query not in query_body
    assert str(jinja_escape(xss_query)) in query_body
    assert html.unescape(str(jinja_escape(xss_query))) == xss_query

    js_source = JS_PATH.read_text(encoding="utf-8")
    assert "innerHTML" not in js_source
    assert "outerHTML" not in js_source
    assert "insertAdjacentHTML" not in js_source
    assert "document.write" not in js_source


def test_missing_or_corrupt_database_returns_graceful_503_without_leaking_paths(
    tmp_path: Path,
) -> None:
    """Verify database failures return 503 with generic messages and no path leaks."""
    missing_csv = tmp_path / "does_not_exist.csv"
    db_path = tmp_path / "broken.db"
    app = create_app(
        {
            "TESTING": True,
            "DB_PATH": str(db_path),
            "ORDERS_CSV": str(missing_csv),
            "TICKETS_CSV": str(TICKETS_CSV),
        }
    )
    client = app.test_client()

    html_resp = client.get("/")
    assert html_resp.status_code == 503
    html_body = html_resp.get_data(as_text=True)
    assert "Support data is temporarily unavailable" in html_body
    assert str(tmp_path) not in html_body

    api_resp = client.get("/api/search", query_string={"q": "DB10231"})
    assert api_resp.status_code == 503
    assert api_resp.get_json() == {"error": "Support database unavailable."}

    # Confirm valid CSV init still restores cleanly when tested explicitly in isolation
    ok_db = tmp_path / "ok.db"
    counts = init_db(ok_db, orders_csv=ORDERS_CSV, tickets_csv=TICKETS_CSV)
    assert counts == {"orders": 1000, "tickets": 143}
