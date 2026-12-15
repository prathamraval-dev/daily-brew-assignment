"""Offline dataset integrity and reproducibility tests for Part C (Phase 2.1)."""

from __future__ import annotations

import csv
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from part_c.generate_data import (
    DATASET_REFERENCE_TIME,
    DEFAULT_ORDERS_PATH,
    DEFAULT_TICKETS_PATH,
    ORDER_HEADERS,
    STARTER_ORDERS,
    STARTER_TICKETS,
    TICKET_HEADERS,
    VALID_ORDER_STATUSES,
    VALID_TICKET_CHANNELS,
    VALID_TICKET_STATUSES,
    generate_datasets,
    generate_orders,
    generate_tickets,
    validate_datasets,
)


def _read_csv_rows(path: Path) -> tuple[tuple[str, ...], list[dict[str, str]]]:
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        headers = tuple(reader.fieldnames or ())
        rows = list(reader)
    return headers, rows


def test_committed_csvs_preserve_starter_records_and_valid_schemas():
    order_headers, orders = _read_csv_rows(DEFAULT_ORDERS_PATH)
    ticket_headers, tickets = _read_csv_rows(DEFAULT_TICKETS_PATH)

    assert order_headers == ORDER_HEADERS
    assert ticket_headers == TICKET_HEADERS
    assert 950 <= len(orders) <= 1050
    assert len(orders) == 1000
    assert len(tickets) > len(STARTER_TICKETS)

    orders_by_id = {row["order_id"]: row for row in orders}
    for starter in STARTER_ORDERS:
        assert orders_by_id[starter["order_id"]] == starter

    tickets_by_id = {row["ticket_id"]: row for row in tickets}
    for starter in STARTER_TICKETS:
        assert tickets_by_id[starter["ticket_id"]] == starter


def test_orders_uniqueness_statuses_timestamps_awbs_and_customer_consistency():
    _, orders = _read_csv_rows(DEFAULT_ORDERS_PATH)

    order_ids = [row["order_id"] for row in orders]
    assert len(order_ids) == len(set(order_ids))

    non_empty_awbs = [row["awb"] for row in orders if row["awb"]]
    assert len(non_empty_awbs) == len(set(non_empty_awbs))

    names_by_phone: dict[str, set[str]] = {}
    orders_per_phone: Counter[str] = Counter()
    packed_empty_awb_count = 0

    for row in orders:
        assert row["status"] in VALID_ORDER_STATUSES
        dt = datetime.fromisoformat(row["created_at"])
        assert dt.year == 2026
        assert int(row["total"]) > 0
        assert len(row["customer_phone"]) == 10 and row["customer_phone"].isdigit()
        assert len(row["pincode"]) == 6 and row["pincode"].isdigit()
        if row["status"] == "packed":
            if row["awb"] == "" and row["courier"] == "":
                packed_empty_awb_count += 1
        else:
            assert row["courier"] != ""
            assert row["awb"] != ""

        names_by_phone.setdefault(row["customer_phone"], set()).add(row["customer_name"])
        orders_per_phone[row["customer_phone"]] += 1

    assert packed_empty_awb_count > 0
    assert all(len(names) == 1 for names in names_by_phone.values())
    assert any(count > 1 for count in orders_per_phone.values())


def test_tickets_uniqueness_edge_cases_and_delayed_shipments():
    _, orders = _read_csv_rows(DEFAULT_ORDERS_PATH)
    _, tickets = _read_csv_rows(DEFAULT_TICKETS_PATH)

    ticket_ids = [row["ticket_id"] for row in tickets]
    assert len(ticket_ids) == len(set(ticket_ids))

    order_phones = {row["customer_phone"] for row in orders}
    open_by_phone: Counter[str] = Counter()
    total_by_phone: Counter[str] = Counter()
    closed_count = 0
    unmatched_phones: set[str] = set()

    for row in tickets:
        datetime.fromisoformat(row["created_at"])
        assert row["status"] in VALID_TICKET_STATUSES
        assert row["channel"] in VALID_TICKET_CHANNELS
        phone = row["customer_phone"]
        total_by_phone[phone] += 1
        if row["status"] == "open":
            open_by_phone[phone] += 1
        else:
            closed_count += 1
        if phone not in order_phones:
            unmatched_phones.add(phone)

    assert any(count > 1 for count in open_by_phone.values())
    assert any(count == 1 for count in open_by_phone.values())
    assert any(total_by_phone[p] > 1 and open_by_phone[p] == 1 for p in total_by_phone)
    assert closed_count > 0
    assert len(unmatched_phones) > 0

    # Confirm both >7d delayed and <=7d recent shipped orders exist against both
    # the Nov 26 snapshot date and Dec 15 dataset reference date.
    for ref_dt in (datetime(2026, 11, 26, 18, 0, 0), DATASET_REFERENCE_TIME):
        shipped_ages = [
            ref_dt - datetime.fromisoformat(row["created_at"])
            for row in orders
            if row["status"] == "shipped"
        ]
        assert any(age > timedelta(days=7) for age in shipped_ages)
        assert any(age <= timedelta(days=7) for age in shipped_ages)


def test_all_ticket_timestamps_do_not_exceed_dataset_reference_date():
    _, tickets = _read_csv_rows(DEFAULT_TICKETS_PATH)
    parsed_timestamps = [datetime.fromisoformat(row["created_at"]) for row in tickets]
    assert parsed_timestamps
    assert all(ts <= DATASET_REFERENCE_TIME for ts in parsed_timestamps)
    assert max(parsed_timestamps).date() <= DATASET_REFERENCE_TIME.date()


def test_generator_is_reproducible_and_matches_committed_csvs(tmp_path: Path):
    dir_a = tmp_path / "run_a"
    dir_b = tmp_path / "run_b"

    summary_a = generate_datasets(
        orders_path=dir_a / "orders.csv",
        tickets_path=dir_a / "tickets.csv",
    )
    summary_b = generate_datasets(
        orders_path=dir_b / "orders.csv",
        tickets_path=dir_b / "tickets.csv",
    )

    assert summary_a == summary_b
    assert (dir_a / "orders.csv").read_bytes() == (dir_b / "orders.csv").read_bytes()
    assert (dir_a / "tickets.csv").read_bytes() == (dir_b / "tickets.csv").read_bytes()

    assert (dir_a / "orders.csv").read_bytes() == DEFAULT_ORDERS_PATH.read_bytes()
    assert (dir_a / "tickets.csv").read_bytes() == DEFAULT_TICKETS_PATH.read_bytes()


def test_validate_datasets_rejects_tampered_starter_duplicate_awb_and_future_ticket():
    orders, _ = generate_orders()
    tickets = generate_tickets(orders)

    tampered_orders = [dict(row) for row in orders]
    tampered_orders[0]["total"] = "999"
    with pytest.raises(ValueError, match="Starter order DB10231 altered"):
        validate_datasets(tampered_orders, tickets)

    dup_awb_orders = [dict(row) for row in orders]
    dup_awb_orders[5]["awb"] = dup_awb_orders[0]["awb"]
    with pytest.raises(ValueError, match="Duplicate non-empty AWB"):
        validate_datasets(dup_awb_orders, tickets)

    future_tickets = [dict(row) for row in tickets]
    future_tickets[-1]["created_at"] = (DATASET_REFERENCE_TIME + timedelta(hours=1)).isoformat()
    with pytest.raises(ValueError, match="exceeds reference_time"):
        validate_datasets(orders, future_tickets)
