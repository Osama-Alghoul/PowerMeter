# Shared helpers for the macOS / Linux scripts (sourced, not run). POSIX sh: works with dash, bash and macOS /bin/sh.

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
[ -f "$ROOT/app/meter.py" ] || ROOT=$(CDPATH= cd -- "$ROOT/.." && pwd)     # sourced from tools/
DATA="${METER_DATA:-$ROOT/data}"
OS=$(uname -s)

# Python 3.10+ : $PY if set, else python3, else python
find_python() {
  for c in "${PY:-}" python3 python; do
    [ -n "$c" ] || continue
    if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' >/dev/null 2>&1; then
      PY=$(command -v "$c"); export PY; return 0
    fi
  done
  return 1
}

python_help() {
  echo " [X] Python 3.10 or newer was not found."
  if [ "$OS" = "Darwin" ]; then
    echo "     Install it from https://www.python.org/downloads/macos/  (or: brew install python)"
  else
    echo "     Install it with your package manager, e.g.:"
    echo "       Ubuntu/Debian:  sudo apt install python3"
    echo "       Fedora:         sudo dnf install python3"
    echo "       Arch:           sudo pacman -S python"
  fi
}

meter_port() {
  p=$("$PY" -c "import json,sys;print(int(json.load(open(sys.argv[1],encoding='utf-8-sig')).get('port',8765)))" "$ROOT/config.json" 2>/dev/null)
  echo "${p:-8765}"
}

# GET or POST a local URL with Python (curl is not on every system). Prints the body; non-zero exit on failure.
http_local() {
  "$PY" - "$1" "$2" <<'EOF'
import sys, urllib.request
method, url = sys.argv[1], sys.argv[2]
try:
    r = urllib.request.urlopen(urllib.request.Request(url, data=b"{}" if method == "POST" else None, method=method), timeout=3)
    sys.stdout.write(r.read().decode("utf-8", "replace"))
except Exception:
    sys.exit(1)
EOF
}

open_url() {
  if [ "$OS" = "Darwin" ]; then open "$1" >/dev/null 2>&1
  elif command -v xdg-open >/dev/null 2>&1; then xdg-open "$1" >/dev/null 2>&1 &
  else echo " Open this in your browser: $1"
  fi
}
