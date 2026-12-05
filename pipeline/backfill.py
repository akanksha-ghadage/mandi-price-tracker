"""Load past prices from the history dataset, for the states and crops in config.yml.

    python -m pipeline.backfill                       # config.yml settings (60 days)
    python -m pipeline.backfill --days 7 --state Maharashtra --commodity Onion

One API query per day, state and crop, so 60 days x 1 state x 5 crops = 300 queries.
Safe to re-run: reports already loaded are replaced, not duplicated.
"""
from __future__ import annotations

import argparse
from datetime import date, timedelta

from . import settings
from .api import DataGovClient
from .db import connect, ensure_tables, upsert_raw


def main(argv=None) -> None:
    config = settings.load_config()["backfill"]
    parser = argparse.ArgumentParser(description="Backfill past mandi prices.")
    parser.add_argument("--days", type=int, default=config["days"])
    parser.add_argument("--state", action="append", help="repeat for several states")
    parser.add_argument("--commodity", action="append", help="repeat for several crops")
    parser.add_argument("--end-date", type=date.fromisoformat, default=date.today() - timedelta(days=1),
                        help="last day to load, YYYY-MM-DD (default: yesterday)")
    args = parser.parse_args(argv)

    states = args.state or config["states"]
    commodities = args.commodity or config["commodities"]
    days = [args.end_date - timedelta(days=n) for n in range(args.days)]

    client = DataGovClient(settings.api_key())
    con = connect(settings.db_path())
    ensure_tables(con)

    total = 0
    for day in sorted(days):
        rows = []
        for state in states:
            for commodity in commodities:
                rows.extend(client.fetch_history(state, commodity, day))
        loaded = upsert_raw(con, rows, source_dataset="history")
        total += loaded
        print(f"{day.isoformat()}: {loaded:>5,} reports")
    con.close()
    print(f"Done. {total:,} reports loaded for {len(states)} state(s) and {len(commodities)} crop(s).")


if __name__ == "__main__":
    main()
