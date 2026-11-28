#!/usr/bin/env bash
# Opens the calendar full-screen. Started automatically when the desktop starts.
URL="http://localhost:${DISPLAY_PORT:-8080}"

# Only one copy.
pgrep -f "chromium.*--app=$URL" >/dev/null && exit 0

# Wait for the calendar server (up to 2 minutes).
for _ in $(seq 60); do curl -fs "$URL/api/events" >/dev/null && break; sleep 2; done

BROWSER="$(command -v chromium || command -v chromium-browser)"

# Stop Chromium offering to "restore pages" after a power cut.
PREFS="$HOME/.config/chromium/Default/Preferences"
[[ -f "$PREFS" ]] && sed -i 's/"exited_cleanly":false/"exited_cleanly":true/; s/"exit_type":"[^"]*"/"exit_type":"Normal"/' "$PREFS"

exec "$BROWSER" --kiosk --app="$URL" --noerrdialogs --disable-infobars --no-first-run \
  --disable-session-crashed-bubble --disable-translate --password-store=basic \
  --check-for-update-interval=31536000 --start-fullscreen
