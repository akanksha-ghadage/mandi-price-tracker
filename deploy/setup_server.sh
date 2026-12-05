#!/usr/bin/env bash
# One-time setup of the server (Ubuntu 24.04, e.g. Oracle Cloud Always Free in Mumbai).
#   curl -fsSL https://raw.githubusercontent.com/akanksha-ghadage/mandi-price-tracker/main/deploy/setup_server.sh | bash
# Then copy your .env into ~/mandi-price-tracker and run deploy/daily.sh once to test.
set -euo pipefail
REPO="https://github.com/akanksha-ghadage/mandi-price-tracker.git"
DIR="$HOME/mandi-price-tracker"

sudo apt-get update -qq
sudo apt-get install -y -qq python3-venv git

# The smallest free servers have 1 GB of memory; swap keeps pip and dbt from running out.
if ! swapon --show | grep -q /swapfile; then
  sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile
  sudo mkswap /swapfile >/dev/null && sudo swapon /swapfile
  grep -q '^/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab >/dev/null
fi

[ -d "$DIR/.git" ] || git clone --quiet "$REPO" "$DIR"
cd "$DIR"
python3 -m venv .venv
.venv/bin/pip install --quiet --upgrade pip
.venv/bin/pip install --quiet -r requirements.txt
mkdir -p logs
chmod +x deploy/daily.sh

# Every day at 02:30 UTC = 08:00 IST. Replaces an older line for this job if there is one.
( crontab -l 2>/dev/null | grep -v 'deploy/daily.sh' || true
  echo "30 2 * * * $DIR/deploy/daily.sh >> $DIR/logs/daily.log 2>&1" ) | crontab -

echo "Set up. Next: copy .env into $DIR, then test with $DIR/deploy/daily.sh"
