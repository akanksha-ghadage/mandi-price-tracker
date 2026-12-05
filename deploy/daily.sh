#!/usr/bin/env bash
# The daily job: load today's prices, reload the last 7 days, rebuild the models, send alerts.
# On this project's Mac, launchd runs it at 08:00 IST and at login (deploy/install_mac_schedule.sh).
# It has to run from India: data.gov.in refuses connections from abroad, so GitHub Actions can't.
set -euo pipefail
cd "$(dirname "$0")/.."
export DUCKDB_PATH="${DUCKDB_PATH:-md:mandi}"
echo "=== started $(date '+%Y-%m-%d %H:%M %Z') ==="

# Just after the Mac wakes, Wi-Fi can take a minute to reconnect.
for _ in $(seq 1 24); do
  curl -s -m 5 -o /dev/null https://api.data.gov.in/ && break
  sleep 5
done

# Reload the last 7 days of history: fills in days the Mac was off,
# and the history dataset arrives a day or two late.
.venv/bin/python -m pipeline.backfill --days 7

# Today's prices for all of India, then dbt build and tests, then Telegram alerts.
.venv/bin/python -m pipeline.run_all

echo "=== finished $(date '+%H:%M') ==="
