#!/bin/sh
# Power Meter - one-time setup for macOS and Linux.
#   sh install.sh                 asks for the price, currency and start-at-login
#   sh install.sh 0.6 USD y       silent: price, currency, start at login (y/n)
. "$(dirname -- "$0")/tools/common.sh"
cd "$ROOT" || exit 1
echo
echo " =============================================="
echo "   Power Meter  -  one-time setup ($OS)"
echo " =============================================="
echo

# ---- 1. Python ----
if ! find_python; then python_help; exit 1; fi
echo " [OK] $("$PY" --version 2>&1)  ($PY)"

# ---- 2. What does this computer support? ----
echo
"$PY" tools/check.py
echo

# ---- 3. Price + currency ----
SILENT=""
if [ -n "$1" ]; then SILENT=1; PRICE=$1; CUR=${2:-\$}; AUTO=${3:-y}; fi
while :; do
  if [ -z "$SILENT" ]; then printf "  Price of 1 kWh on your bill (number, e.g. 0.6): "; read -r PRICE; fi
  if "$PY" tools/setup_config.py price "$PRICE" >/dev/null 2>&1; then break; fi
  echo "  Please type a number like 0.6"
  [ -n "$SILENT" ] && exit 1
done
if [ -z "$SILENT" ]; then printf "  Currency name or symbol (e.g. SAR, USD, JOD, NIS): "; read -r CUR; fi
[ -n "$CUR" ] || CUR='$'
"$PY" tools/setup_config.py save "$PRICE" "$CUR" || { echo " [X] Could not write config.json"; exit 1; }
echo " [OK] config.json saved  (you can edit it any time)"
PORT=$(meter_port)

# ---- 4. App menu entry (Linux) ----
if [ "$OS" != "Darwin" ]; then
  APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
  mkdir -p "$APPS"
  cat > "$APPS/powermeter.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=Power Meter
Comment=Open the Power Meter dashboard (starts the meter if needed)
Exec=/bin/sh -c '/bin/sh "$ROOT/tools/run-background.sh" & sleep 2; xdg-open http://127.0.0.1:$PORT'
Icon=battery
Terminal=false
Categories=Utility;System;
DESKTOP
  echo " [OK] Added \"Power Meter\" to your applications menu"
fi

# ---- 5. Start at login? ----
echo
if [ -z "$SILENT" ]; then
  printf "  Start the meter automatically when you log in? (Y/n, Enter = yes): "; read -r AUTO
fi
case "$AUTO" in n|N|no|NO) ;; *) sh tools/autostart.sh on ;; esac

# ---- 6. Start now ----
echo
echo " Starting the meter..."
nohup sh tools/run-background.sh >/dev/null 2>&1 &
tries=0
until http_local GET "http://127.0.0.1:$PORT/api/state" >/dev/null; do
  tries=$((tries + 1))
  if [ "$tries" -ge 15 ]; then
    echo " [X] The meter did not start. Run  sh run.sh  to see the error message (log: $DATA/meter.log)."
    exit 1
  fi
  sleep 2
done
echo " [OK] Running:  http://127.0.0.1:$PORT"
open_url "http://127.0.0.1:$PORT"
echo
echo " Stop it:       sh stop.sh"
echo " Uninstall:     sh uninstall.sh"
echo " Read START-HERE.html for the full guide."
echo
echo " Made by Osama Alghoul  -  portfolio: osssghoul.com"
echo
