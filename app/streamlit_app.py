"""Mandi Price Tracker: the public web app.

    streamlit run app/streamlit_app.py

Reads the tables dbt builds in the `marts` schema. Locally it uses data/mandi.duckdb.
On Streamlit Community Cloud, add DUCKDB_PATH = "md:mandi" and MOTHERDUCK_TOKEN to the
app's Secrets so it reads the cloud copy that GitHub Actions updates every morning.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Tuple

import altair as alt
import duckdb
import pandas as pd
import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parent.parent
LOCAL_DB = PROJECT_ROOT / "data" / "mandi.duckdb"
SOURCE_URL = "https://data.gov.in/resource/current-daily-price-various-commodities-various-markets-mandi"

st.set_page_config(page_title="Mandi Price Tracker", page_icon="🌾", layout="wide")


# ---------- data access ----------

def _setting(name: str) -> str:
    """Streamlit secrets first, then environment variables, then .env."""
    try:
        if name in st.secrets:
            return str(st.secrets[name])
    except Exception:  # no secrets file when running locally
        pass
    if os.environ.get(name):
        return os.environ[name]
    env_file = PROJECT_ROOT / ".env"
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            if line.strip().startswith(f"{name}="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def _database() -> Tuple[str, bool]:
    path = _setting("DUCKDB_PATH")
    if path.startswith("md:"):
        token = _setting("MOTHERDUCK_TOKEN")
        if token:
            os.environ["motherduck_token"] = token
        return path, True
    return (path or str(LOCAL_DB)), False


@st.cache_data(ttl=3600, show_spinner=False)
def query(sql: str, params: tuple = ()) -> pd.DataFrame:
    """Open, query, close. Results are cached for an hour; the data changes once a day.
    Closing straight away means the local pipeline can still write to the file."""
    path, is_cloud = _database()
    con = duckdb.connect(path, read_only=not is_cloud)
    try:
        return con.execute(sql, list(params)).df()
    finally:
        con.close()


def money(value: float) -> str:
    return f"₹{value:,.0f}"


def show_table(df: pd.DataFrame, names: dict, money_cols=(), pct_cols=(), date_cols=()) -> None:
    """Rename columns, round rupees to whole numbers, and format them consistently."""
    df = df.rename(columns=names)[list(names.values())]
    config = {}
    for col in money_cols:
        df[col] = df[col].round(0)
        config[col] = st.column_config.NumberColumn(format="localized")
    for col in pct_cols:
        df[col] = df[col].round(0) + 0.0  # + 0.0 turns -0 into 0, so it doesn't show as "-0%"
        config[col] = st.column_config.NumberColumn(format="%+.0f%%")
    for col in date_cols:
        config[col] = st.column_config.DateColumn(format="DD MMM YYYY")
    st.dataframe(df, hide_index=True, column_config=config)


# ---------- page ----------

st.title("🌾 Mandi Price Tracker")
st.caption(
    "Which mandi is paying the most for your crop, how prices are moving, and sudden price "
    "jumps or crashes. Prices are in ₹ per quintal (100 kg), as reported to Agmarknet."
)

path, is_cloud = _database()
if not is_cloud and not Path(path).exists():
    st.info("No data yet. Run `python -m pipeline.backfill` and `python -m pipeline.run_all` first.")
    st.stop()

try:
    options = query(
        "select state, district, commodity, max(price_date) as latest "
        "from marts.mart_price_signals group by all"
    )
except duckdb.Error:
    st.info("The data models haven't been built yet. Run `python -m pipeline.dbt build`.")
    st.stop()

if options.empty:
    st.info("No prices loaded yet.")
    st.stop()

# Sidebar: what the visitor wants to see
with st.sidebar:
    st.header("Choose")
    states = sorted(options["state"].unique())
    state = st.selectbox("State", states, index=states.index("Maharashtra") if "Maharashtra" in states else 0)

    in_state = options[options["state"] == state]
    crops = sorted(in_state["commodity"].unique())
    commodity = st.selectbox("Crop", crops, index=crops.index("Onion") if "Onion" in crops else 0)

    districts = sorted(in_state.loc[in_state["commodity"] == commodity, "district"].unique())
    district = st.selectbox("District", ["All districts"] + districts)

    st.divider()
    st.caption(f"Data: [Agmarknet via data.gov.in]({SOURCE_URL}). Updated every morning.")

district_filter = "" if district == "All districts" else "and district = ?"
district_params: tuple = () if district == "All districts" else (district,)

# Each mandi's most recent report within the last 7 days of data
latest = query(
    f"""
    with scope as (
        select * from marts.mart_price_signals
        where state = ? and commodity = ? {district_filter}
    )
    select market, district, price_date, modal_price, min_price, max_price,
           median_price_prev_30d, pct_vs_prev_30d_median, is_price_alert
    from scope
    where price_date >= (select max(price_date) from scope) - interval 6 days
    qualify row_number() over (partition by market_id order by price_date desc) = 1
    order by modal_price desc
    """,
    (state, commodity) + district_params,
)

if latest.empty:
    st.warning(f"No recent {commodity} prices for {district if district_filter else state}.")
    st.stop()

newest = pd.Timestamp(latest["price_date"].max())
where = district if district_filter else state
st.subheader(f"{commodity} in {where}")
st.caption(f"Latest reports up to {newest:%d %b %Y}. Mandis that reported in the last 7 days.")

best = latest.iloc[0]
c1, c2, c3 = st.columns(3)
c1.metric("Best price", money(best["modal_price"]), help=f"Reported on {pd.Timestamp(best['price_date']):%d %b}")
c1.caption(f"at **{best['market']}** ({best['district']})")
c2.metric("Typical price (median)", money(latest["modal_price"].median()))
c3.metric("Mandis reporting", f"{len(latest)}")

# Best-paying mandis
st.markdown("#### Best-paying mandis")
show_table(
    latest,
    {"market": "Mandi", "district": "District", "modal_price": "Price (₹)", "min_price": "Min (₹)",
     "max_price": "Max (₹)", "pct_vs_prev_30d_median": "vs its 30-day normal", "price_date": "Reported"},
    money_cols=["Price (₹)", "Min (₹)", "Max (₹)"],
    pct_cols=["vs its 30-day normal"],
    date_cols=["Reported"],
)

# Price trend for the top mandis
st.markdown("#### Price trend, last 60 days")
top_markets = latest["market"].head(3).tolist()
chosen = st.multiselect("Mandis to compare", latest["market"].tolist(), default=top_markets)
if chosen:
    trend = query(
        f"""
        select price_date, market, modal_price
        from marts.mart_price_signals
        where state = ? and commodity = ? {district_filter}
          and market in (select unnest(?))
          and price_date >= ?::date - interval 60 days
        order by price_date
        """,
        (state, commodity) + district_params + (chosen, newest.date()),
    )
    chart = (
        alt.Chart(trend)
        .mark_line(point=True)
        .encode(
            x=alt.X("price_date:T", title=None),
            y=alt.Y("modal_price:Q", title="₹ per quintal", scale=alt.Scale(zero=False)),
            color=alt.Color("market:N", title="Mandi"),
            tooltip=[
                alt.Tooltip("market:N", title="Mandi"),
                alt.Tooltip("price_date:T", title="Date", format="%d %b %Y"),
                alt.Tooltip("modal_price:Q", title="Price (₹)", format=",.0f"),
            ],
        )
        .properties(height=360, width="container")
    )
    st.altair_chart(chart)

# Sudden moves
st.markdown("#### Sudden price moves, last 7 days")
st.caption("A mandi's price at least 25% above or below its own median over the previous 30 days.")
alerts = query(
    f"""
    select price_date, market, district, modal_price, median_price_prev_30d, pct_vs_prev_30d_median
    from marts.mart_price_signals
    where state = ? and commodity = ? {district_filter}
      and is_price_alert
      and price_date >= ?::date - interval 6 days
    order by price_date desc, abs(pct_vs_prev_30d_median) desc
    """,
    (state, commodity) + district_params + (newest.date(),),
)
if alerts.empty:
    st.write("No sudden moves this week.")
else:
    show_table(
        alerts,
        {"price_date": "Date", "market": "Mandi", "district": "District", "modal_price": "Price (₹)",
         "median_price_prev_30d": "30-day normal (₹)", "pct_vs_prev_30d_median": "Change"},
        money_cols=["Price (₹)", "30-day normal (₹)"],
        pct_cols=["Change"],
        date_cols=["Date"],
    )

# Gaps between mandis in the same district
st.markdown("#### Same district, different price")
st.caption("On the latest day, how much more the best mandi paid than the lowest one in the same district.")
spread = query(
    f"""
    select district, best_market, best_price, lowest_market, lowest_price, price_gap, mandis_reporting
    from marts.mart_district_spread
    where state = ? and commodity = ? {district_filter}
      and price_date = (
          select max(price_date) from marts.mart_district_spread
          where state = ? and commodity = ?
      )
    order by price_gap desc
    limit 10
    """,
    (state, commodity) + district_params + (state, commodity),
)
if spread.empty:
    st.write("Not enough mandis reported on the same day to compare.")
else:
    show_table(
        spread,
        {"district": "District", "best_market": "Best mandi", "best_price": "Best price (₹)",
         "lowest_market": "Lowest mandi", "lowest_price": "Lowest price (₹)", "price_gap": "Gap (₹)",
         "mandis_reporting": "Mandis"},
        money_cols=["Best price (₹)", "Lowest price (₹)", "Gap (₹)"],
    )

st.divider()
st.caption(
    "These are prices mandis reported to Agmarknet; some report late or not every day. "
    "Quality and variety change the price you'll get, and transport costs money, so check "
    "locally before travelling. Not financial advice."
)
