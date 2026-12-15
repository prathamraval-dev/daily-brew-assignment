"""Flask application factory and routes for the Part C Order Tracking Support Tool."""

from __future__ import annotations

import logging
import os
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping

from flask import Flask, Response, jsonify, render_template, request

from part_c.db import DEFAULT_DB_PATH, get_connection, init_db
from part_c.generate_data import (
    DATASET_REFERENCE_TIME,
    DEFAULT_ORDERS_PATH,
    DEFAULT_TICKETS_PATH,
)
from part_c.services.dashboard import (
    DashboardSummary,
    get_dashboard_summary,
    serialize_search_result,
    serialize_ticket_summary,
)
from part_c.services.orders import DELAY_THRESHOLD_DAYS, search_orders
from part_c.services.tickets import list_open_tickets

logger = logging.getLogger(__name__)

MAX_SEARCH_QUERY_LENGTH = 100
_ALLOWED_TICKET_FILTERS = frozenset({"all", "multi_open", "delayed"})


def _parse_reference_time(raw_value: Any) -> datetime:
    """Resolve an injectable reference timestamp from config without failing unexpectedly."""
    if isinstance(raw_value, datetime):
        return raw_value
    if isinstance(raw_value, str) and raw_value.strip():
        return datetime.fromisoformat(raw_value.strip())
    return DATASET_REFERENCE_TIME


def _validate_search_query(raw_query: str | None) -> tuple[str, str | None]:
    """Sanitize and validate the search input, returning ``(cleaned_query, error_message)``."""
    if raw_query is None:
        return "", None
    cleaned = raw_query.strip()
    if not cleaned:
        return "", None
    if len(cleaned) > MAX_SEARCH_QUERY_LENGTH:
        return "", (
            f"Search query must be {MAX_SEARCH_QUERY_LENGTH} characters or fewer."
        )
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in cleaned):
        return "", "Search query contains unsupported control characters."
    return cleaned, None


def _ensure_database_initialized(app: Flask) -> None:
    """Ensure SQLite schema exists and seed from CSVs when tables are empty."""
    init_db(
        Path(app.config["DB_PATH"]),
        orders_csv=Path(app.config["ORDERS_CSV"]),
        tickets_csv=Path(app.config["TICKETS_CSV"]),
        rebuild=False,
    )


def create_app(test_config: Mapping[str, Any] | None = None) -> Flask:
    """Create and configure the Part C Order Tracking Support Flask application."""
    app = Flask(
        __name__,
        template_folder="templates",
        static_folder="static",
    )

    app.config.from_mapping(
        DB_PATH=os.environ.get("PART_C_DB_PATH") or str(DEFAULT_DB_PATH),
        ORDERS_CSV=os.environ.get("PART_C_ORDERS_CSV") or str(DEFAULT_ORDERS_PATH),
        TICKETS_CSV=os.environ.get("PART_C_TICKETS_CSV") or str(DEFAULT_TICKETS_PATH),
        REFERENCE_TIME=DATASET_REFERENCE_TIME,
        DELAY_DAYS=DELAY_THRESHOLD_DAYS,
        AUTO_INIT_DB=True,
    )
    if test_config is not None:
        app.config.update(test_config)

    if app.config.get("AUTO_INIT_DB", True):
        try:
            _ensure_database_initialized(app)
        except (sqlite3.Error, OSError, ValueError, FileNotFoundError) as exc:
            logger.warning("Part C database startup initialization error: %s", type(exc).__name__)

    @app.after_request
    def _set_security_headers(response: Response) -> Response:
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "img-src 'self' data:; base-uri 'self'; form-action 'self'",
        )
        return response

    @app.get("/")
    def index() -> tuple[str, int] | str:
        """Render the Daily Brew internal support dashboard."""
        raw_query = request.args.get("q")
        cleaned_query, search_error = _validate_search_query(raw_query)

        ticket_filter = request.args.get("filter", "all").strip().lower()
        if ticket_filter not in _ALLOWED_TICKET_FILTERS:
            ticket_filter = "all"

        ref_time = _parse_reference_time(app.config.get("REFERENCE_TIME"))
        delay_days = int(app.config.get("DELAY_DAYS", DELAY_THRESHOLD_DAYS))

        try:
            if app.config.get("AUTO_INIT_DB", True):
                _ensure_database_initialized(app)

            with closing(get_connection(Path(app.config["DB_PATH"]))) as conn:
                summary = get_dashboard_summary(
                    conn,
                    reference_time=ref_time,
                    delay_days=delay_days,
                )
                search_result = (
                    search_orders(
                        conn,
                        cleaned_query,
                        reference_time=ref_time,
                        delay_days=delay_days,
                    )
                    if cleaned_query and search_error is None
                    else None
                )
                all_open_tickets = list_open_tickets(
                    conn,
                    reference_time=ref_time,
                    delay_days=delay_days,
                )
        except (sqlite3.Error, OSError, ValueError, FileNotFoundError) as exc:
            logger.warning("Part C dashboard load error: %s", type(exc).__name__)
            return (
                render_template(
                    "index.html",
                    summary=DashboardSummary(0, 0, 0, 0),
                    search_query=raw_query or "",
                    search_performed=False,
                    search_error=None,
                    search_result=None,
                    open_tickets=[],
                    total_open_tickets=0,
                    ticket_filter="all",
                    reference_time_display=ref_time.strftime("%Y-%m-%d %H:%M"),
                    db_error="Support data is temporarily unavailable. Please verify the CSV/SQLite configuration.",
                ),
                503,
            )

        if ticket_filter == "multi_open":
            filtered_tickets = [
                item for item in all_open_tickets if item.has_multiple_open_tickets
            ]
        elif ticket_filter == "delayed":
            filtered_tickets = [
                item for item in all_open_tickets if item.has_delayed_order
            ]
        else:
            filtered_tickets = all_open_tickets

        return render_template(
            "index.html",
            summary=summary,
            search_query=cleaned_query if search_error is None else (raw_query or ""),
            search_performed=bool(cleaned_query and search_error is None),
            search_error=search_error,
            search_result=search_result,
            open_tickets=filtered_tickets,
            total_open_tickets=len(all_open_tickets),
            ticket_filter=ticket_filter,
            reference_time_display=ref_time.strftime("%Y-%m-%d %H:%M"),
            db_error=None,
        )

    @app.get("/api/search")
    def api_search() -> tuple[Response, int] | Response:
        """Search orders by phone, order ID, or AWB and return JSON results."""
        raw_query = request.args.get("q")
        cleaned_query, search_error = _validate_search_query(raw_query)
        if search_error is not None:
            return jsonify({"error": search_error, "orders": []}), 400

        ref_time = _parse_reference_time(app.config.get("REFERENCE_TIME"))
        delay_days = int(app.config.get("DELAY_DAYS", DELAY_THRESHOLD_DAYS))

        try:
            if app.config.get("AUTO_INIT_DB", True):
                _ensure_database_initialized(app)
            with closing(get_connection(Path(app.config["DB_PATH"]))) as conn:
                result = search_orders(
                    conn,
                    cleaned_query,
                    reference_time=ref_time,
                    delay_days=delay_days,
                )
        except (sqlite3.Error, OSError, ValueError, FileNotFoundError) as exc:
            logger.warning("Part C API search error: %s", type(exc).__name__)
            return jsonify({"error": "Support database unavailable."}), 503

        return jsonify(serialize_search_result(result))

    @app.get("/api/tickets")
    def api_tickets() -> tuple[Response, int] | Response:
        """Return dashboard summary metrics and open tickets with suggested replies."""
        ref_time = _parse_reference_time(app.config.get("REFERENCE_TIME"))
        delay_days = int(app.config.get("DELAY_DAYS", DELAY_THRESHOLD_DAYS))

        try:
            if app.config.get("AUTO_INIT_DB", True):
                _ensure_database_initialized(app)
            with closing(get_connection(Path(app.config["DB_PATH"]))) as conn:
                summary = get_dashboard_summary(
                    conn,
                    reference_time=ref_time,
                    delay_days=delay_days,
                )
                tickets = list_open_tickets(
                    conn,
                    reference_time=ref_time,
                    delay_days=delay_days,
                )
        except (sqlite3.Error, OSError, ValueError, FileNotFoundError) as exc:
            logger.warning("Part C API tickets error: %s", type(exc).__name__)
            return jsonify({"error": "Support database unavailable."}), 503

        return jsonify(
            {
                "summary": {
                    "total_orders": summary.total_orders,
                    "open_tickets": summary.open_tickets,
                    "delayed_shipped_orders": summary.delayed_shipped_orders,
                    "customers_with_multiple_open_tickets": summary.customers_with_multiple_open_tickets,
                },
                "tickets": [serialize_ticket_summary(item) for item in tickets],
            }
        )

    @app.errorhandler(404)
    def _not_found(_error: Any) -> tuple[Response | str, int]:
        if request.path.startswith("/api/"):
            return jsonify({"error": "Endpoint not found."}), 404
        return "Page not found.", 404

    @app.errorhandler(405)
    def _method_not_allowed(_error: Any) -> tuple[Response | str, int]:
        if request.path.startswith("/api/"):
            return jsonify({"error": "Method not allowed."}), 405
        return "Method not allowed.", 405

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=5000, debug=False)
