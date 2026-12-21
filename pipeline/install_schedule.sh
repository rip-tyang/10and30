#!/usr/bin/env bash
set -euo pipefail

LABEL="xyz.10and30.daily"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PLIST_PATH="$HOME/Library/LaunchAgents/${LABEL}.plist"
PYTHON_BIN="${REPO_ROOT}/.venv/bin/python"
LOG_FILE="${REPO_ROOT}/.cache/launchd.log"

cmd="${1:-status}"

install_agent() {
  mkdir -p "$HOME/Library/LaunchAgents" "${REPO_ROOT}/.cache"

  cat > "$PLIST_PATH" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>${LABEL}</string>
  <key>WorkingDirectory</key>
  <string>${REPO_ROOT}</string>
  <key>ProgramArguments</key>
  <array>
    <string>${PYTHON_BIN}</string>
    <string>${REPO_ROOT}/pipeline/auto_update.py</string>
  </array>
  <key>EnvironmentVariables</key>
  <dict>
    <key>PATH</key>
    <string>/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin</string>
  </dict>
  <key>StartCalendarInterval</key>
  <dict>
    <key>Hour</key>
    <integer>9</integer>
    <key>Minute</key>
    <integer>0</integer>
  </dict>
  <key>StandardOutPath</key>
  <string>${LOG_FILE}</string>
  <key>StandardErrorPath</key>
  <string>${LOG_FILE}</string>
</dict>
</plist>
EOF

  launchctl bootout "gui/$(id -u)" "$PLIST_PATH" 2>/dev/null || true
  launchctl bootstrap "gui/$(id -u)" "$PLIST_PATH"
  echo "Installed & loaded ${LABEL} (daily at 09:00 local time)."
  echo "Plist: ${PLIST_PATH}"
  echo "Log  : ${REPO_ROOT}/.cache/auto_update.log"
}

uninstall_agent() {
  launchctl bootout "gui/$(id -u)" "$PLIST_PATH" 2>/dev/null || true
  rm -f "$PLIST_PATH"
  echo "Uninstalled ${LABEL}."
}

status_agent() {
  if [[ -f "$PLIST_PATH" ]]; then
    echo "Plist exists: $PLIST_PATH"
  else
    echo "Plist not installed."
  fi
  launchctl print "gui/$(id -u)/${LABEL}" 2>/dev/null | head -n 20 || echo "Agent not currently loaded."
}

run_now() {
  launchctl kickstart -k "gui/$(id -u)/${LABEL}"
  echo "Triggered ${LABEL}. Check ${REPO_ROOT}/.cache/auto_update.log"
}

case "$cmd" in
  install)   install_agent ;;
  uninstall) uninstall_agent ;;
  status)    status_agent ;;
  run-now)   run_now ;;
  *)
    echo "Usage: $0 {install|uninstall|status|run-now}"
    exit 1
    ;;
esac
