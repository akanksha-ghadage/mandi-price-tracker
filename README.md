# 🌾 Mandi Price Tracker

**Live app:** [mandi-price-tracker-akanksha-ghadage.streamlit.app](https://mandi-price-tracker-akanksha-ghadage.streamlit.app/)

Find the mandi paying the most for your crop today, see how prices are moving, and get an alert when a price jumps or crashes.

![The app, showing which mandis pay the most for a crop](docs/app.png)

## The problem

Farmers and small traders usually sell at the nearest mandi. Another mandi 30–40 km away may be paying noticeably more for the same crop that day, but there's no easy way to know. Onion and tomato prices can also crash or spike within days, and small sellers often find out too late.

The government publishes daily prices from thousands of mandis on Agmarknet. The data is there, but the portal is hard to use on a phone, and it doesn't compare mandis or warn anyone when prices move.

## What it does

- **Best-paying mandis:** for a state, district and crop, ranks mandis by their latest reported price.
- **Price trends:** the last 60 days for the mandis you pick.
- **Sudden moves:** flags a mandi whose price is at least 25% above or below its own normal (median of the previous 30 days).
- **Same district, different price:** how much more the best mandi paid than the lowest in the same district.
- **Daily Telegram alerts** with the biggest moves, sent every morning.

## How it works

```mermaid
flowchart LR
    A[data.gov.in API<br/>Agmarknet prices] -->|Python, 08:00 IST<br/>on a Mac in India| B[(DuckDB / MotherDuck<br/>raw.mandi_prices)]
    B --> C[dbt: clean, model, test]
    C --> D[(marts)]
    D --> E[Streamlit app<br/>public]
    D --> F[Alert script] --> G[Telegram channel]
    D -.->|10:00 IST freshness<br/>and data tests| H[GitHub Actions]
```

| Step | Code | What happens |
|---|---|---|
| Load | `pipeline/ingest_today.py`, `pipeline/backfill.py` | Calls the API, stores every row as text in `raw.mandi_prices`. Re-running a day replaces it, never duplicates it. |
| Model | `dbt/models/` | Cleans and types the data, maps renamed places, removes duplicates, builds a star schema and the price signals. |
| Test | `dbt/tests/`, `dbt/models/**/schema.yml`, `tests/` | dbt data tests, a dbt unit test for the alert rule, and pytest for the Python code. |
| Serve | `app/streamlit_app.py` | Public web app on Streamlit Community Cloud. |
| Alert | `pipeline/alerts.py` | Sends new alerts to Telegram, and remembers what it sent. |
| Schedule | `deploy/daily.sh` | launchd on a Mac in India runs load, model and alert at 08:00 IST and at login (`deploy/install_mac_schedule.sh`). |
| Check | `.github/workflows/` | GitHub Actions runs the tests on every push, and at 10:00 IST checks that today's data arrived and passes the data tests. |

## Project layout

```
pipeline/        Python: API client, loaders, alerts, dbt runner
dbt/             dbt project: staging and mart models, seeds, data tests, unit test
app/             Streamlit app (and its own small requirements.txt for Streamlit Cloud)
tests/           pytest unit tests for the Python code
.github/         tests on every push, and the daily data check
deploy/          the daily job and the script that schedules it on a Mac
config.yml       which states and crops to backfill and alert on
```

## Data

Two datasets from the Ministry of Agriculture & Farmers Welfare, both via the data.gov.in API:

| Dataset | Used for | Size |
|---|---|---|
| [Current Daily Price of Various Commodities from Various Markets (Mandi)](https://data.gov.in/resource/current-daily-price-various-commodities-various-markets-mandi) | Daily load | ~16,000 rows a day, all India |
| [Variety-wise Daily Market Prices Data of Commodity](https://www.data.gov.in/resource/variety-wise-daily-market-prices-data-commodity) | Backfill of past prices | 83M+ rows since 2006 |

A cleaned copy of the prices is on Kaggle: [India Mandi Prices](https://www.kaggle.com/datasets/akankshaghadage/india-mandi-prices-cleaned-daily-crops-2026).

Prices are in ₹ per quintal (100 kg). The *modal price* is the price most trades happened at that day.

**Problems found in the data, and how the pipeline handles them**

| Problem | Example | Fix |
|---|---|---|
| data.gov.in refuses connections from outside India | From GitHub Actions (US servers) the first request timed out on connect; from India it answers in under a second | The download runs on a Mac in India; GitHub only tests and checks |
| The API silently drops Python's default user agent | Requests hang until they time out; the same URL works in curl | The client sends its own `User-Agent` (and a test checks it) |
| Slow, sometimes empty replies | ~6 seconds a request; occasional empty body | Retries with back-off |
| Stray spaces in names | `'APMC Vaijpur '`, `'Pune(Khadiki) '` | Trimmed in `stg_mandi_prices` |
| Places renamed over time | `Kerala` → `Keralam`, `Ahmednagar` → `Ahilyanagar` | Mapped by the seeds `state_name_map` and `district_name_map`, so a mandi's history doesn't split in two |
| Prices stored as text in older rows | `'2862'` | Kept as text in raw, cast in staging |
| Two datasets use different field names | `Modal_Price` vs `modal_price` | Normalised on load |
| The API sends exact duplicate rows | 827 of 17,826 rows in the 6 Dec 2026 all-India feed were copies, same prices | Dropped on load; one row per mandi × crop × variety × grade × day |
| The same report loaded twice or from both datasets | | Keep the most recent load |
| Impossible prices | zero, or minimum above maximum | Flagged `is_valid_price = false`, left out of the marts, and a test warns if they pass 5% |
| Several varieties of a crop at one mandi on one day | Onion "Red" and "Local" | The signals use the median across varieties |

## Data model

| Table | One row per | Notes |
|---|---|---|
| `staging.stg_mandi_prices` | mandi × crop × variety × grade × day | Clean, typed, de-duplicated |
| `marts.dim_market` | mandi | State, district, first/last report |
| `marts.dim_commodity` | crop | |
| `marts.fct_daily_price` | mandi × crop × variety × grade × day | Valid prices only |
| `marts.mart_price_signals` | mandi × crop × day | 7-day average, previous 30-day median, % change, alert flag |
| `marts.mart_district_spread` | district × crop × day | Best vs lowest mandi |

The alert rule is set in `dbt/dbt_project.yml` (`alert_threshold_pct`, `min_history_days`) and tested by the unit test `alert_needs_a_big_move_and_enough_history`.

## Run it on your laptop

You need Python 3.9 or newer; 3.11 is best (it's what GitHub Actions uses, and newer dbt versions need 3.10+).

1. Get a free API key: register at [data.gov.in](https://data.gov.in), then copy the key from *My Account*.
2. Set up:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   cp .env.example .env      # then paste your API key into .env
   ```
3. Load 60 days of history for the crops in `config.yml`. That's 300 API queries at a few seconds each, so about 30 minutes; try `--days 7` first:
   ```bash
   python -m pipeline.backfill
   ```
4. Load today's prices, build the models, run all tests, print alerts:
   ```bash
   python -m pipeline.run_all
   ```
5. Open the app:
   ```bash
   streamlit run app/streamlit_app.py
   ```

Other useful commands: `python -m pipeline.dbt test` (data tests only), `python -m pipeline.alerts --dry-run`, `pytest`.

## Put it online (free)

1. **Database:** sign up at [MotherDuck](https://motherduck.com) (free plan) and create an access token.
2. **GitHub:** push this repo (public). Under *Settings → Secrets and variables → Actions*, add `MOTHERDUCK_TOKEN` for the daily data check.
3. **Daily job, from India:** data.gov.in refuses connections from abroad, so GitHub Actions can't download the prices. This project runs the job on a Mac with launchd. Set `DUCKDB_PATH=md:mandi` and your keys in `.env`, load the history once with `python -m pipeline.backfill`, then schedule the job:
   ```bash
   bash deploy/install_mac_schedule.sh
   ```
   It runs every day at 08:00 and at login, and if the Mac is asleep at 08:00 it runs when it wakes. Each run reloads the last 7 days, so days the Mac was off fill in by themselves. Its log is `logs/daily.log`. For a job that runs even when the laptop is off, put `deploy/daily.sh` on a small always-on server in India and run it from cron.
4. **App:** on [Streamlit Community Cloud](https://share.streamlit.io), create an app from this repo with the main file `app/streamlit_app.py`. Under *Advanced settings*, choose Python 3.11 and add these *Secrets*:
   ```toml
   DUCKDB_PATH = "md:mandi"
   MOTHERDUCK_TOKEN = "your token (use a read-only one if your MotherDuck plan offers it)"
   ```
5. **Telegram (optional):** create a bot with [@BotFather](https://t.me/BotFather), create a public channel and add the bot as an admin. Then put `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID=@yourchannelname` in `.env`.

Things to know:
- If the Mac is off for more than two days, the 10:00 IST data check fails and GitHub emails you. The app shows the last prices loaded until the Mac is back.
- Free Streamlit apps sleep after 12 hours without visitors, and the first visitor waits while it wakes. Open it before you send it to anyone.
- GitHub turns off scheduled workflows in a public repo after 60 days with no commits, which would stop the daily data check (not the Mac's job). Push something at least every two months.
- Package versions are pinned. To upgrade DuckDB, change it in both `requirements.txt` and `app/requirements.txt`, and check first that MotherDuck supports the new version.

## Design decisions

- **Raw data stays raw.** Every API value is stored as text, and all cleaning happens in dbt, so any fix can be re-run over the full history.
- **Re-runs are safe.** Loading a day twice replaces that day's rows instead of duplicating them.
- **"Normal" is the mandi's own recent median**, not the state average: mandis differ in quality and location, so each is compared with itself. The median ignores one-off spikes better than the mean.
- **Alerts need history.** A mandi needs at least 5 reports in the previous 30 days before it can trigger one, so rare reporters don't create noise.
- **DuckDB locally, MotherDuck in the cloud.** The same SQL runs in both, and nothing needs installing to work on a laptop.

## Findings

**Onion at Lasalgaon, early December 2026.** From 3 to 5 December the app showed onion at Lasalgaon, in Nashik district, selling 27% to 32% below its own median of the previous 30 days.

That is a drop against the mandi's own recent price, not proof of a wider crash. The figures don't include transport cost or differences in quality, so compare nearby mandis before deciding where to sell.

## Next steps

- [ ] Power BI version of the dashboard (`.pbix` and screenshots in `powerbi/`)
- [ ] "Nearby mandis" by distance, using district or mandi coordinates
- [ ] Hindi and Marathi labels
- [ ] A/B test two alert formats on the Telegram channel

## Contributing

Help is welcome, including from first-time contributors. Read [CONTRIBUTING.md](CONTRIBUTING.md) or pick a [good first issue](https://github.com/akanksha-ghadage/mandi-price-tracker/labels/good%20first%20issue).

## Licence

Code is under the [MIT licence](LICENSE). The price data has its own licence, below.

## Credits

Price data: Agmarknet, Ministry of Agriculture & Farmers Welfare, Government of India, published on data.gov.in under the Government Open Data License – India.
