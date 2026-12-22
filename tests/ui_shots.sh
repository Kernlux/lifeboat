#!/bin/bash
# Launch Lifeboat UI in a sandbox HOME, screenshot each tab, kill it. Never touches real HOME.
cd "$(dirname "$0")/.."
H=$(mktemp -d /tmp/lb-ui.XXXX); mkdir -p "$H/.config/lifeboat"
echo '{"accepted_terms":"1.0.0"}' > "$H/.config/lifeboat/config.json"
[ "$1" = "--terms" ] && rm "$H/.config/lifeboat/config.json"
HOME=$H /usr/bin/python3 -m lifeboat > /tmp/lb-ui.log 2>&1 &
PID=$!
sleep 4
ADDR=$(hyprctl clients -j | python3 -c "import sys,json;c=[c for c in json.load(sys.stdin) if c['class']=='com.omarchystore.Lifeboat'];print(c[0]['address'] if c else '')")
[ -n "$ADDR" ] || { echo "no window"; cat /tmp/lb-ui.log; kill $PID; exit 1; }
geo() { hyprctl clients -j | python3 -c "import sys,json;c=[c for c in json.load(sys.stdin) if c['address']=='$ADDR'][0];print(f\"{c['at'][0]},{c['at'][1]} {c['size'][0]}x{c['size'][1]}\")"; }
# make the window float at a fixed size so the capture region is exactly the window
hyprctl dispatch focuswindow address:$ADDR >/dev/null; sleep 0.3
hyprctl dispatch setfloating address:$ADDR >/dev/null
hyprctl dispatch resizewindowpixel "exact 900 700,address:$ADDR" >/dev/null
hyprctl dispatch centerwindow >/dev/null; sleep 1
grim -g "$(geo)" /tmp/lb-backup.png
# switch tabs via keyboard: focus the window, Ctrl+PageDown
hyprctl dispatch focuswindow address:$ADDR >/dev/null
sleep 0.5; hyprctl dispatch sendshortcut "CTRL,Page_Down,address:$ADDR" >/dev/null; sleep 1
grim -g "$(geo)" /tmp/lb-restore.png
hyprctl dispatch sendshortcut "CTRL,Page_Down,address:$ADDR" >/dev/null; sleep 1
grim -g "$(geo)" /tmp/lb-settings.png
kill $PID; rm -rf "$H"
grep -v MESA /tmp/lb-ui.log | grep -iE "warn|error|traceback" | head
echo done
