#!/usr/bin/env bash
# DOS: run the desktop (bars, menus, desktop icons) for this sway session and
# restart it if it crashes. Started by the sway config with exec_always, so
# one copy per session: later starts exit at once while the first is running.
set -u

lock="${XDG_RUNTIME_DIR:-/tmp}/dos-desktop.lock"
exec 9>"$lock"
flock -n 9 || exit 0

fails=0
while swaymsg -q -t get_version 2>/dev/null; do
  start=$SECONDS
  if command -v systemd-cat >/dev/null 2>&1; then
    PYTHONPATH=/usr/local/lib/dos-ui systemd-cat -t dos-ui python3 -m dosui
  else
    PYTHONPATH=/usr/local/lib/dos-ui python3 -m dosui
  fi
  rc=$?
  swaymsg -q -t get_version 2>/dev/null || break
  # Left on purpose (dos-ui quit): stop.
  (( rc == 0 )) && break
  if (( SECONDS - start < 20 )); then
    fails=$((fails + 1))
  else
    fails=0
  fi
  if (( fails >= 5 )); then
    notify-send -u critical "DOS desktop" "The desktop keeps crashing. See: journalctl -t dos-ui" 2>/dev/null
    break
  fi
  sleep 1
done
