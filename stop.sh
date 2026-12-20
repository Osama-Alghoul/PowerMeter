#!/bin/sh
# Stops the meter (it will not restart until you start it again or log in).
. "$(dirname -- "$0")/tools/common.sh"
find_python || { python_help; exit 1; }
if http_local POST "http://127.0.0.1:$(meter_port)/api/shutdown" >/dev/null; then
  echo " Power Meter stopped."
else
  echo " Power Meter was not running."
fi
