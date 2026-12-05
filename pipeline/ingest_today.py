"""Load today's mandi prices into raw.mandi_prices.

    python -m pipeline.ingest_today                                  # all of India (~16,000 rows)
    python -m pipeline.ingest_today --state Maharashtra --commodity Onion   # small test load
"""
from __future__ import annotations

import argparse
from collections import Counter

from . import settings
from .api import DataGovClient
from .db import connect, ensure_tables, upsert_raw


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description="Load today's mandi prices.")
    parser.add_argument("--state", help="only this state (useful for quick tests)")
    parser.add_argument("--commodity", help="only this crop, spelled as Agmarknet spells it")
    args = parser.parse_args(argv)

    client = DataGovClient(settings.api_key())
    rows = client.fetch_current_prices(state=args.state, commodity=args.commodity)
    if not rows:
        raise SystemExit("The API returned no rows. Check the filters, or try again later.")

    con = connect(settings.db_path())
    ensure_tables(con)
    loaded = upsert_raw(con, rows, source_dataset="current")
    con.close()

    dates = Counter(r["arrival_date"] for r in rows)
    copies = len(rows) - loaded
    note = f" ({copies:,} duplicate rows in the feed dropped)" if copies else ""
    print(f"Loaded {loaded:,} price reports{note}. Arrival dates: {dict(dates.most_common(3))}")


if __name__ == "__main__":
    main()
