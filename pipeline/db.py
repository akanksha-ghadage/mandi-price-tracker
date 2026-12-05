"""DuckDB helpers. Both loaders write into one raw table, raw.mandi_prices."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import List

import duckdb
import pandas as pd

from .api import RAW_FIELDS

# The fields that identify one price report. Used to make loads safe to re-run.
REPORT_KEY = ["state", "district", "market", "commodity", "variety", "grade", "arrival_date"]

RAW_TABLE_DDL = """
create schema if not exists raw;
create table if not exists raw.mandi_prices (
    state          varchar,
    district       varchar,
    market         varchar,
    commodity      varchar,
    commodity_code varchar,
    variety        varchar,
    grade          varchar,
    arrival_date   varchar,   -- dd/mm/yyyy, exactly as the API sends it
    min_price      varchar,   -- prices stay text here; dbt casts them in staging
    max_price      varchar,
    modal_price    varchar,
    source_dataset varchar,   -- 'current' (daily load) or 'history' (backfill)
    loaded_at      timestamp
);
create table if not exists raw.sent_alerts (
    price_date   date,
    market_id    varchar,
    commodity_id varchar,
    sent_at      timestamp
);
"""


def connect(path: str) -> duckdb.DuckDBPyConnection:
    if path.startswith("md:"):
        database = path[3:].split("?")[0] or "my_db"
        con = duckdb.connect("md:")
        con.execute(f'create database if not exists "{database}"')
        con.execute(f'use "{database}"')
        return con
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(path)


def ensure_tables(con: duckdb.DuckDBPyConnection) -> None:
    con.execute(RAW_TABLE_DDL)


def upsert_raw(con: duckdb.DuckDBPyConnection, rows: List[dict], source_dataset: str) -> int:
    """Insert rows. An earlier copy of the same report from the same dataset is replaced,
    so loading the same day twice never creates duplicates."""
    if not rows:
        return 0
    incoming = pd.DataFrame(rows, columns=RAW_FIELDS).drop_duplicates(subset=REPORT_KEY, keep="last")
    incoming["source_dataset"] = source_dataset
    incoming["loaded_at"] = datetime.now(timezone.utc).replace(tzinfo=None)

    columns = RAW_FIELDS + ["source_dataset", "loaded_at"]
    same_report = " and ".join(f"r.{c} is not distinct from i.{c}" for c in REPORT_KEY)
    con.register("incoming", incoming)
    try:
        con.begin()
        con.execute(
            f"delete from raw.mandi_prices r using incoming i where r.source_dataset = ? and {same_report}",
            [source_dataset],
        )
        con.execute(
            f"insert into raw.mandi_prices ({', '.join(columns)}) select {', '.join(columns)} from incoming"
        )
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.unregister("incoming")
    return len(incoming)
