"""Tests for loading into DuckDB and formatting alerts. Uses an in-memory database."""
from datetime import date

import duckdb
import pandas as pd

from pipeline.alerts import TELEGRAM_LIMIT, format_messages
from pipeline.db import ensure_tables, upsert_raw


def report(price="2000", market="Lasalgaon"):
    return {"state": "Maharashtra", "district": "Nashik", "market": market, "commodity": "Onion",
            "commodity_code": None, "variety": "Red", "grade": "FAQ", "arrival_date": "05/12/2026",
            "min_price": "1500", "max_price": "2500", "modal_price": price}


def test_loading_the_same_day_twice_does_not_duplicate():
    con = duckdb.connect()
    ensure_tables(con)
    upsert_raw(con, [report("2000"), report("1800", market="Pimpalgaon")], "current")
    upsert_raw(con, [report("2100")], "current")  # a corrected price arrives later

    rows = con.execute("select market, modal_price from raw.mandi_prices order by market").fetchall()
    assert rows == [("Lasalgaon", "2100"), ("Pimpalgaon", "1800")]


def test_history_and_current_copies_are_both_kept_in_raw():
    # dbt's staging model picks one; raw keeps everything that arrived.
    con = duckdb.connect()
    ensure_tables(con)
    upsert_raw(con, [report()], "current")
    upsert_raw(con, [report()], "history")
    assert con.execute("select count(*) from raw.mandi_prices").fetchone()[0] == 2


def alerts_frame(n):
    return pd.DataFrame({
        "price_date": [date(2026, 12, 5)] * n,
        "market_id": [f"m{i}" for i in range(n)],
        "commodity_id": ["c1"] * n,
        "state": ["Maharashtra"] * n,
        "district": ["Nashik"] * n,
        "market": [f"Mandi number {i}" for i in range(n)],
        "commodity": ["Onion"] * n,
        "modal_price": [2850.0] * n,
        "median_price_prev_30d": [2160.0] * n,
        "pct_vs_prev_30d_median": [31.9 if i % 2 else -28.4 for i in range(n)],
    })


def test_alert_message_reads_well():
    message = format_messages(alerts_frame(2))[0]
    assert "05 Dec 2026" in message
    assert "📉 Onion, Mandi number 0 (Nashik, Maharashtra): ₹2,850, -28% vs ₹2,160" in message
    assert "📈" in message


def test_long_alert_lists_are_split_under_telegram_limit():
    messages = format_messages(alerts_frame(200))
    assert len(messages) > 1
    assert all(len(m) <= TELEGRAM_LIMIT for m in messages)
    assert sum(m.count("Mandi number") for m in messages) == 200


def test_no_alerts_means_no_messages():
    assert format_messages(alerts_frame(0)) == []
