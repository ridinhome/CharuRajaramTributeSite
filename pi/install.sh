#!/usr/bin/env bash
# One-time setup for the family calendar on a Raspberry Pi 4.
# Run as your normal user (not root) from anywhere:  bash ~/family-calendar/pi/install.sh
set -euo pipefail

APP_DIR="$(cd "$(dirname "$0")/.." && pwd)"
USER_NAME="$(id -un)"
TZ_NAME="${TIMEZONE:-America/New_York}"

if [[ $EUID -eq 0 ]]; then echo "Run this as your normal user, not with sudo."; exit 1; fi

echo "==> Installing system packages"
sudo apt-get update
sudo apt-get install -y python3 python3-venv git curl
# Chromium is called "chromium" on current Raspberry Pi OS and "chromium-browser" on older releases.
sudo apt-get install -y chromium || sudo apt-get install -y chromium-browser
sudo apt-get install -y fonts-inter || true   # nicer font; optional

echo "==> Creating Python environment"
python3 -m venv "$APP_DIR/.venv"
"$APP_DIR/.venv/bin/pip" install --upgrade pip -q
"$APP_DIR/.venv/bin/pip" install -r "$APP_DIR/requirements.txt" -q

if [[ ! -f "$APP_DIR/.env" ]]; then
  cp "$APP_DIR/.env.example" "$APP_DIR/.env"
  chmod 600 "$APP_DIR/.env"
  echo "    Created $APP_DIR/.env (fill in your Apple ID + app-specific password)."
fi

echo "==> Setting time zone to $TZ_NAME"
sudo timedatectl set-timezone "$TZ_NAME"

echo "==> Installing the calendar server as a service"
sudo tee /etc/systemd/system/family-calendar.service >/dev/null <<UNIT
[Unit]
Description=Family calendar display server
Wants=network-online.target
After=network-online.target

[Service]
User=$USER_NAME
WorkingDirectory=$APP_DIR
ExecStart=$APP_DIR/.venv/bin/python3 $APP_DIR/display/server.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
UNIT
sudo systemctl daemon-reload
sudo systemctl enable --now family-calendar.service

echo "==> Starting the calendar full-screen when the desktop starts"
chmod +x "$APP_DIR/pi/kiosk.sh"
mkdir -p "$HOME/.config/labwc" "$HOME/.config/autostart"
# labwc (current Raspberry Pi OS desktop)
touch "$HOME/.config/labwc/autostart"
grep -q "family-calendar" "$HOME/.config/labwc/autostart" || \
  echo "$APP_DIR/pi/kiosk.sh &  # family-calendar" >> "$HOME/.config/labwc/autostart"
# XDG autostart (older Wayfire / X11 desktops)
cat > "$HOME/.config/autostart/family-calendar.desktop" <<DESK
[Desktop Entry]
Type=Application
Name=Family Calendar
Exec=$APP_DIR/pi/kiosk.sh
X-GNOME-Autostart-enabled=true
DESK

if command -v raspi-config >/dev/null; then
  echo "==> Desktop autologin on, screen blanking off"
  sudo raspi-config nonint do_boot_behaviour B4 || true
  sudo raspi-config nonint do_blanking 1 || true
fi

cat <<DONE

Done. Next:
  1. nano $APP_DIR/.env          # Apple ID + app-specific password
  2. $APP_DIR/.venv/bin/python3 $APP_DIR/icloud_calendar.py   # create the Family calendar (once)
  3. sudo systemctl restart family-calendar
  4. sudo reboot                  # the calendar opens full-screen on the TV
DONE
