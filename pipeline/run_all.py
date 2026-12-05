"""The whole daily job: load today's prices, rebuild the models, send alerts.

    python -m pipeline.run_all

GitHub Actions runs exactly this every morning.
"""
from __future__ import annotations

import sys

from . import alerts, ingest_today
from .dbt import run_dbt


def main() -> None:
    print("1/3 Loading today's prices")
    ingest_today.main([])

    print("\n2/3 Building models and running data tests (dbt build)")
    if run_dbt(["build"]) != 0:
        sys.exit("dbt build failed, so no alerts were sent. See the dbt output above.")

    print("\n3/3 Sending alerts")
    alerts.main([])


if __name__ == "__main__":
    main()
