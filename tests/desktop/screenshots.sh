#!/usr/bin/env bash
# Start the DOS desktop on a virtual 1366x768 screen (headless sway, software
# rendering), open every panel and save a screenshot of each to $OUT.
# Fails if the desktop logs a Python traceback.
#
#   tests/desktop/screenshots.sh [OUT]     run as a normal user on Arch with the
#                                          packages from modules/25-desktop installed
set -uo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
OUT="${1:-$PWD/desktop-shots}"
mkdir -p "$OUT"
export XDG_RUNTIME_DIR; XDG_RUNTIME_DIR=$(mktemp -d)
chmod 700 "$XDG_RUNTIME_DIR"
export WLR_BACKENDS=headless WLR_RENDERER=pixman WLR_LIBINPUT_NO_DEVICES=1 WLR_HEADLESS_OUTPUTS=2
export XDG_CONFIG_HOME="$XDG_RUNTIME_DIR/config" XDG_CACHE_HOME="$XDG_RUNTIME_DIR/cache"
mkdir -p "$XDG_CONFIG_HOME"
log="$OUT/desktop.log"

# The DOS sway config without the session programs, at the laptop's size.
cfg="$XDG_RUNTIME_DIR/sway.conf"
grep -vE '^(exec|exec_always|include) ' "$repo/modules/20-display/files/sway/config" > "$cfg"
cat >> "$cfg" <<'CFG'
output HEADLESS-1 resolution 1366x768 position 0 0
output HEADLESS-2 resolution 1920x1080 position 1366 0
CFG

sway -c "$cfg" >"$OUT/sway.log" 2>&1 &
sway_pid=$!
for _ in $(seq 50); do
  SWAYSOCK=$(find "$XDG_RUNTIME_DIR" -maxdepth 1 -name 'sway-ipc.*.sock' | head -n1)
  [[ -n $SWAYSOCK ]] && swaymsg -s "$SWAYSOCK" -q -t get_version 2>/dev/null && break
  sleep 0.2
done
export SWAYSOCK
[[ -n $SWAYSOCK ]] || { echo "sway didn't start"; cat "$OUT/sway.log"; exit 1; }
export WAYLAND_DISPLAY; WAYLAND_DISPLAY=$(find "$XDG_RUNTIME_DIR" -maxdepth 1 -name 'wayland-*' ! -name '*.lock' -printf '%f\n' | head -n1)

PYTHONPATH="$repo/modules/25-desktop/files/ui" python3 -m dosui >"$log" 2>&1 &
ui_pid=$!
ui() { python3 "$repo/modules/25-desktop/files/bin/dos-ui" "$@"; }
for _ in $(seq 50); do ui ping >/dev/null 2>&1 && break; sleep 0.2; done

shot() { sleep "${2:-1.5}"; grim -o HEADLESS-1 "$OUT/$1.png"; echo "shot: $1"; }
both() { sleep "${2:-1.5}"; grim "$OUT/$1.png"; echo "shot: $1"; }

swaymsg -q "focus output HEADLESS-1"
shot 01-desktop 3
ui start;     shot 02-start-menu;    ui close
ui control;   shot 03-control-centre; ui close
ui wifi;      shot 04-wifi;          ui close
ui bluetooth; shot 05-bluetooth;     ui close
ui sound;     shot 06-sound;         ui close
ui power;     shot 07-power;         ui close
ui menu;      shot 08-dos-menu;      ui close
ui calendar;  shot 09-calendar;      ui close
swaymsg -q "exec foot --app-id dos-shell"; swaymsg -q "exec foot"
shot 10-windows 2.5
swaymsg -q "workspace number 2; exec foot -T 'On the monitor'"
sleep 1.5; swaymsg -q "focus output HEADLESS-1"
ui overview;  both 11-mission-control 3; ui close
ui settings displays;  shot 12-settings-displays 2.5
ui settings wallpaper; shot 13-settings-wallpaper
ui settings wifi;      shot 14-settings-wifi
ui settings keys;      shot 15-settings-keys
ui settings about;     shot 16-settings-about
swaymsg -q '[app_id="dos-ui"] kill'
ui show-desktop; shot 17-show-desktop
both 18-both-screens 0.5

ui quit; sleep 1
kill "$sway_pid" 2>/dev/null
wait "$ui_pid" 2>/dev/null
if grep -q "Traceback" "$log"; then
  echo "The desktop logged errors:"; cat "$log"; exit 1
fi
echo "Screenshots in $OUT"
