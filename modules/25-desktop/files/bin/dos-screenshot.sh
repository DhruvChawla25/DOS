#!/usr/bin/env bash
# DOS screenshot: whole screen (the focused one), or `dos-screenshot area` to
# drag a box. Saves to ~/Pictures/Screenshots and copies it to the clipboard.
set -euo pipefail
dir="${XDG_PICTURES_DIR:-$HOME/Pictures}/Screenshots"
mkdir -p "$dir"
file="$dir/Screenshot $(date '+%Y-%m-%d at %H.%M.%S').png"
if [[ ${1:-} == area ]]; then
  geom=$(slurp -d) || exit 0
  grim -g "$geom" "$file"
else
  out=$(swaymsg -t get_outputs | jq -r 'first(.[] | select(.focused)).name')
  grim -o "$out" "$file"
fi
wl-copy < "$file" 2>/dev/null || true
notify-send -a DOS -i "$file" "Screenshot saved" "Pictures › Screenshots (also copied)" || true
