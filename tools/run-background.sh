#!/bin/sh
# Runs the meter in the background and restarts it if it stops on its own (same job as run-hidden.vbs on Windows).
# Exits quietly if the meter is already running (exit code 3) or was stopped on purpose (stopped.flag).
. "$(dirname -- "$0")/common.sh"
find_python || exit 1
mkdir -p "$DATA"
FLAG="$DATA/stopped.flag"
LOG="$DATA/meter.log"
rm -f "$FLAG"
cd "$ROOT" || exit 1

while :; do
  if [ -f "$LOG" ] && [ "$(wc -c < "$LOG")" -gt 524288 ]; then mv -f "$LOG" "$LOG.old"; fi
  echo "── $(date '+%Y-%m-%d %H:%M:%S') start" >> "$LOG"
  "$PY" "$ROOT/app/meter.py" >> "$LOG" 2>&1 < /dev/null
  rc=$?
  [ "$rc" -eq 3 ] && exit 0          # already running
  [ -f "$FLAG" ] && exit 0           # stopped on purpose (dashboard menu, stop.sh, uninstall.sh)
  sleep 30                           # stopped by itself: start it again in 30 seconds
done
