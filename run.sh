#!/bin/sh
# Runs the meter in this terminal so you can see messages and errors (Ctrl+C to stop).
. "$(dirname -- "$0")/tools/common.sh"
cd "$ROOT" || exit 1
find_python || { python_help; exit 1; }
PORT=$(meter_port)
( sleep 2; open_url "http://127.0.0.1:$PORT" ) &
exec "$PY" "$ROOT/app/meter.py"
