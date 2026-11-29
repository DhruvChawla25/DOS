#!/usr/bin/env bash
# DOS lock screen: the wallpaper, blurred-free, with a blue ring. Used by the
# Lock buttons, Super+L and before sleep (swayidle).
set -u
img="${XDG_CACHE_HOME:-$HOME/.cache}/dos/lock.png"
args=(-f --show-failed-attempts --indicator-radius 90 --indicator-thickness 8
      --inside-color 1e1e24cc --ring-color 0a84ffcc --key-hl-color ffffffcc
      --line-color 00000000 --separator-color 00000000 --text-color f2f2f7ff
      --inside-ver-color 1e1e24cc --ring-ver-color 30d158cc --text-ver-color f2f2f7ff
      --inside-wrong-color 1e1e24cc --ring-wrong-color ff453acc --text-wrong-color f2f2f7ff
      --inside-clear-color 1e1e24cc --ring-clear-color 0a84ffcc --text-clear-color f2f2f7ff
      --font Inter --font-size 22)
if [[ -r $img ]]; then
  args+=(-i "$img" -s fill)
else
  args+=(-c 101426)
fi
exec swaylock "${args[@]}"
