#!/usr/bin/env bash
# Schedules deploy/daily.sh on this Mac with launchd: every day at 08:00 and at login.
# If the Mac is asleep at 08:00, macOS runs the job when it wakes. Run once:
#   bash deploy/install_mac_schedule.sh
# Run it now:  launchctl kickstart gui/$(id -u)/com.mandipricetracker.daily
# Remove it:   launchctl bootout gui/$(id -u)/com.mandipricetracker.daily
set -euo pipefail
PROJECT="$(cd "$(dirname "$0")/.." && pwd)"
LABEL="com.mandipricetracker.daily"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"

mkdir -p "$PROJECT/logs" "$HOME/Library/LaunchAgents"
chmod +x "$PROJECT/deploy/daily.sh"

cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>$LABEL</string>
  <key>ProgramArguments</key>
  <array>
    <string>/usr/bin/caffeinate</string>
    <string>-i</string>
    <string>/bin/bash</string>
    <string>$PROJECT/deploy/daily.sh</string>
  </array>
  <key>WorkingDirectory</key>
  <string>$PROJECT</string>
  <key>StartCalendarInterval</key>
  <dict>
    <key>Hour</key>
    <integer>8</integer>
    <key>Minute</key>
    <integer>0</integer>
  </dict>
  <key>RunAtLoad</key>
  <true/>
  <key>StandardOutPath</key>
  <string>$PROJECT/logs/daily.log</string>
  <key>StandardErrorPath</key>
  <string>$PROJECT/logs/daily.log</string>
</dict>
</plist>
EOF

plutil -lint "$PLIST" >/dev/null
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
echo "Scheduled daily at 08:00 and at login. Log: $PROJECT/logs/daily.log"
