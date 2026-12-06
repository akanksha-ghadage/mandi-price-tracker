#!/usr/bin/env bash
# The daily job: load today's prices, reload the last 7 days, rebuild the models, send alerts.
# On this project's Mac, launchd runs it at 08:00 IST and at login (deploy/install_mac_schedule.sh).
# It has to run from India: data.gov.in refuses connections from abroad, so GitHub Actions can't.
set -uo pipefail
cd "$(dirname "$0")/.."
export DUCKDB_PATH="${DUCKDB_PATH:-md:mandi}"

ATTEMPTS=4

# Just after the Mac wakes, Wi-Fi can take a minute or two to come back.
# Wait until both data.gov.in and MotherDuck answer (any HTTP reply counts).
wait_for_network() {
  for _ in $(seq 1 24); do
    if curl -s -m 5 -o /dev/null https://api.data.gov.in/ \
       && curl -s -m 5 -o /dev/null https://api.motherduck.com/; then
      return 0
    fi
    sleep 5
  done
  echo "Network still not ready after 2 minutes; trying anyway."
}

run_once() {
  wait_for_network
  # Reload the last 7 days of history: fills in days the Mac was off,
  # and the history dataset arrives a day or two late.
  .venv/bin/python -m pipeline.backfill --days 7 || return 1
  # Today's prices for all of India, then dbt build and tests, then Telegram alerts.
  .venv/bin/python -m pipeline.run_all || return 1
}

echo "=== started $(date '+%Y-%m-%d %H:%M %Z') ==="

# A dropped connection or a brief MotherDuck outage shouldn't cost a day of data, so try again
# after 5, 10 and 15 minutes. Every step is safe to repeat: loads overwrite the same rows, and
# alerts that were already sent aren't sent twice.
for attempt in $(seq 1 "$ATTEMPTS"); do
  if run_once; then
    echo "=== finished $(date '+%H:%M') on attempt $attempt ==="
    exit 0
  fi
  if [ "$attempt" -lt "$ATTEMPTS" ]; then
    echo "--- attempt $attempt failed at $(date '+%H:%M'); trying again in $((attempt * 5)) minutes ---"
    sleep $((attempt * 300))
  fi
done

echo "=== FAILED after $ATTEMPTS attempts at $(date '+%H:%M') ==="
exit 1
