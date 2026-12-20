#!/bin/sh
# Removes Power Meter from login startup and the app menu, and (if you want) deletes your data.
. "$(dirname -- "$0")/tools/common.sh"
cd "$ROOT" || exit 1
echo
echo " =============================================="
echo "   Power Meter  -  uninstall"
echo " =============================================="
echo
printf "  Remove Power Meter from this computer? (y/N): "; read -r OK
case "$OK" in y|Y) ;; *) echo " Nothing changed."; exit 0 ;; esac

# ---- 1. Stop the meter (the background runner sees the stop flag and exits too) ----
if find_python && http_local POST "http://127.0.0.1:$(meter_port)/api/shutdown" >/dev/null; then
  echo " [OK] Meter stopped."; sleep 2
else
  echo " [i]  Meter was not running."
fi

# ---- 2. Login startup and app menu ----
sh tools/autostart.sh off >/dev/null
rm -f "${XDG_DATA_HOME:-$HOME/.local/share}/applications/powermeter.desktop"
echo " [OK] Removed from login startup and the app menu."

# ---- 3. Your data (kept unless you say so) ----
echo
printf "  Also delete your recorded data and settings (data folder, config.json)? (y/N): "; read -r DEL
case "$DEL" in
  y|Y) rm -rf "$DATA" "$ROOT/config.json"; echo " [OK] Data deleted." ;;
  *)   echo " [i]  Data kept in: $DATA" ;;
esac
echo
echo " Done. You can now delete this folder:  $ROOT"
echo
