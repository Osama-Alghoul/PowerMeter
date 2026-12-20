#!/bin/sh
# Start the meter when you log in:   tools/autostart.sh on | off
#   Linux: ~/.config/autostart/powermeter.desktop  (GNOME, KDE, XFCE, Cinnamon, MATE...)
#   macOS: ~/Library/LaunchAgents/local.powermeter.plist
. "$(dirname -- "$0")/common.sh"
RUNNER="$ROOT/tools/run-background.sh"
LABEL=local.powermeter

if [ "$OS" = "Darwin" ]; then
  FILE="$HOME/Library/LaunchAgents/$LABEL.plist"
else
  FILE="${XDG_CONFIG_HOME:-$HOME/.config}/autostart/powermeter.desktop"
fi

xml_escape() { printf '%s' "$1" | sed -e 's/&/\&amp;/g' -e 's/</\&lt;/g' -e 's/>/\&gt;/g'; }

case "$1" in
  on)
    mkdir -p "$(dirname "$FILE")"
    if [ "$OS" = "Darwin" ]; then
      cat > "$FILE" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array><string>/bin/sh</string><string>$(xml_escape "$RUNNER")</string></array>
  <key>RunAtLoad</key><true/>
  <key>ProcessType</key><string>Background</string>
</dict>
</plist>
PLIST
    else
      cat > "$FILE" <<DESKTOP
[Desktop Entry]
Type=Application
Name=Power Meter
Comment=Measure how much electricity this computer uses
Exec=/bin/sh "$RUNNER"
Icon=battery
Terminal=false
X-GNOME-Autostart-enabled=true
DESKTOP
    fi
    echo " [OK] Will start when you log in."
    ;;
  off)
    if [ -f "$FILE" ]; then rm -f "$FILE"; echo " [OK] Removed from login startup."; else echo " Was not enabled."; fi
    ;;
  *)
    echo "usage: $0 on | off"; exit 2 ;;
esac
