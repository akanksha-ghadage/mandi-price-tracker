"""Send price alerts to a Telegram channel, or print them if Telegram isn't set up.

    python -m pipeline.alerts             # send (or print, without Telegram settings)
    python -m pipeline.alerts --dry-run   # always just print

An alert is a mandi whose price is far from its own 30-day median. The rule lives in
dbt (mart_price_signals.is_price_alert); this script only picks, formats and sends.
Alerts already sent are recorded in raw.sent_alerts and never sent twice.
"""
from __future__ import annotations

import argparse
import os
from datetime import datetime, timezone
from typing import List

import pandas as pd
import requests

from . import settings
from .db import connect, ensure_tables

TELEGRAM_LIMIT = 4000  # Telegram allows 4096 characters a message; keep a margin


def fetch_alerts(con, states: List[str], commodities: List[str], limit: int) -> pd.DataFrame:
    """Unsent alerts from the latest date that has data for these states and crops."""
    return con.execute(
        """
        with scope as (
            select * from marts.mart_price_signals
            where state in (select unnest(?)) and commodity in (select unnest(?))
        )
        select s.price_date, s.market_id, s.commodity_id, s.state, s.district, s.market,
               s.commodity, s.modal_price, s.median_price_prev_30d, s.pct_vs_prev_30d_median
        from scope s
        where s.is_price_alert
          and s.price_date = (select max(price_date) from scope)
          and not exists (
              select 1 from raw.sent_alerts a
              where a.price_date = s.price_date
                and a.market_id = s.market_id
                and a.commodity_id = s.commodity_id
          )
        order by abs(s.pct_vs_prev_30d_median) desc
        limit ?
        """,
        [states, commodities, limit],
    ).df()


def format_messages(alerts: pd.DataFrame) -> List[str]:
    """Turn alerts into one or more Telegram messages, each under the length limit."""
    if alerts.empty:
        return []
    day = pd.Timestamp(alerts["price_date"].iloc[0]).strftime("%d %b %Y")
    header = f"🌾 Mandi price alerts for {day}\n(₹ per quintal, compared with the mandi's own 30-day median)\n"
    lines = []
    for row in alerts.itertuples():
        arrow = "📈" if row.pct_vs_prev_30d_median > 0 else "📉"
        lines.append(
            f"{arrow} {row.commodity}, {row.market} ({row.district}, {row.state}): "
            f"₹{row.modal_price:,.0f}, {row.pct_vs_prev_30d_median:+.0f}% vs ₹{row.median_price_prev_30d:,.0f}"
        )
    footer = "\nReported prices from Agmarknet. Check locally before travelling."

    messages, current = [], header
    for line in lines:
        if len(current) + len(line) + 1 > TELEGRAM_LIMIT - len(footer):
            messages.append(current)
            current = header
        current += "\n" + line
    messages.append(current + "\n" + footer)
    return messages


def send_telegram(token: str, chat_id: str, text: str) -> None:
    response = requests.post(
        f"https://api.telegram.org/bot{token}/sendMessage",
        data={"chat_id": chat_id, "text": text, "disable_web_page_preview": "true"},
        timeout=30,
    )
    response.raise_for_status()


def record_sent(con, alerts: pd.DataFrame) -> None:
    sent = alerts[["price_date", "market_id", "commodity_id"]].copy()
    sent["sent_at"] = datetime.now(timezone.utc).replace(tzinfo=None)
    con.register("sent", sent)
    con.execute("insert into raw.sent_alerts select price_date, market_id, commodity_id, sent_at from sent")
    con.unregister("sent")


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description="Send mandi price alerts.")
    parser.add_argument("--dry-run", action="store_true", help="print the messages instead of sending")
    args = parser.parse_args(argv)

    config = settings.load_config()["alerts"]
    con = connect(settings.db_path())
    ensure_tables(con)
    alerts = fetch_alerts(con, config["states"], config["commodities"], config["max_alerts_per_message"])
    if alerts.empty:
        print("No new price alerts.")
        return

    messages = format_messages(alerts)
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "")
    if args.dry_run or not (token and chat_id):
        if not args.dry_run:
            print("Telegram is not set up (TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID), so printing instead.\n")
        print("\n\n".join(messages))
        return

    for message in messages:
        send_telegram(token, chat_id, message)
    record_sent(con, alerts)
    con.close()
    print(f"Sent {len(alerts)} alert(s) in {len(messages)} message(s).")


if __name__ == "__main__":
    main()
