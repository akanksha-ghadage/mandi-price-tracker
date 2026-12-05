#!/usr/bin/env bash
# The daily job on the Mumbai server. cron runs it at 02:30 UTC (08:00 IST):
#   30 2 * * * $HOME/mandi-price-tracker/deploy/daily.sh >> $HOME/mandi-price-tracker/logs/daily.log 2>&1
# It runs on a server in India because data.gov.in refuses connections from abroad.
set -euo pipefail
cd "$(dirname "$0")/.."
export DUCKDB_PATH="${DUCKDB_PATH:-md:mandi}"
echo "=== $(date -u '+%Y-%m-%d %H:%M UTC') ==="

# Pick up any code pushed to GitHub since yesterday.
git pull --ff-only --quiet
.venv/bin/pip install --quiet -r requirements.txt

# Reload the last 7 days of history: fills in any day a run missed,
# and the history dataset arrives a day or two late.
.venv/bin/python -m pipeline.backfill --days 7

# Today's prices for all of India, then dbt build and tests, then Telegram alerts.
.venv/bin/python -m pipeline.run_all
