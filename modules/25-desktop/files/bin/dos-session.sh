#!/usr/bin/env bash
# DOS session: what the login screen starts. Sets up the environment, then sway
# (which starts the DOS desktop). Logs go to the journal: journalctl -t sway
export XDG_CURRENT_DESKTOP=sway XDG_SESSION_DESKTOP=sway XDG_SESSION_TYPE=wayland
# Java (TLauncher) draws blank windows under sway without this.
export _JAVA_AWT_WM_NONREPARENTING=1
export MOZ_ENABLE_WAYLAND=1
if command -v systemd-cat >/dev/null 2>&1; then
  exec systemd-cat -t sway sway
fi
exec sway
