#!/usr/bin/env bash
# DOS: put the screens back the way they were last set (extend left/right/above,
# mirror, laptop only, monitor only) when a monitor is plugged in. Run by kanshi.
set -u
cmds=/usr/local/share/dos/commands
read -r mode side < "${XDG_CONFIG_HOME:-$HOME/.config}/dos/display-mode" 2>/dev/null || mode=extend
case ${mode:-extend} in
  mirror | single | external) exec "$cmds/$mode" ;;
  *) exec "$cmds/extend" "${side:-right}" ;;
esac
