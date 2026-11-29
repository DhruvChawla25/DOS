#!/usr/bin/env bash
# DOS module 25: the desktop. Top bar (DOS menu, Wi-Fi/Bluetooth/sound
# dropdowns, Control Centre, clock), Windows-style taskbar with Start and
# power, desktop icons and wallpaper, Mission Control, Settings, notifications,
# lock screen, and the DOS login screen (greetd + ReGreet).
set -euo pipefail
# shellcheck source-path=SCRIPTDIR source=../../lib/dos.sh
source "$(dirname "$0")/../../lib/dos.sh"
dos_require_user

files="modules/25-desktop/files"
src="$DOS_ROOT/$files"

# The desktop app (Python + GTK 3 + layer shell), its icons and font.
dos_pkg python python-gobject python-cairo gtk3 gtk-layer-shell librsvg \
  papirus-icon-theme inter-font adwaita-icon-theme
# Notifications, lock, idle, screenshots, mirroring, clipboard.
dos_pkg mako libnotify swaylock swayidle grim slurp wl-clipboard wl-mirror jq
# Wi-Fi (NetworkManager is in the base install), Bluetooth, sound control,
# permission prompts for power/Wi-Fi from the desktop, a file manager.
dos_pkg networkmanager bluez bluez-utils libpulse polkit thunar
# Login screen.
dos_pkg greetd greetd-regreet cage

# ---- The desktop app -----------------------------------------------------------
sudo rm -rf /usr/local/lib/dos-ui/dosui
sudo install -d /usr/local/lib/dos-ui/dosui
sudo install -m644 "$src"/ui/dosui/*.py "$src"/ui/dosui/style.css /usr/local/lib/dos-ui/dosui/
python3 -m py_compile "$src"/ui/dosui/*.py
dos_file "$files/bin/dos-ui"            /usr/local/bin/dos-ui 755
dos_file "$files/bin/dos-desktop.sh"    /usr/local/bin/dos-desktop 755
dos_file "$files/bin/dos-lock.sh"       /usr/local/bin/dos-lock 755
dos_file "$files/bin/dos-screenshot.sh" /usr/local/bin/dos-screenshot 755
dos_file "$files/bin/dos-session.sh"    /usr/local/bin/dos-session 755

# Logo, wallpapers (and a PNG of the default one for the login screen).
dos_file "$files/dos-logo.svg" /usr/share/dos/dos-logo.svg
for w in "$src"/wallpapers/*.svg; do
  dos_file "$files/wallpapers/$(basename "$w")" "/usr/share/dos/wallpapers/$(basename "$w")"
done
tmp=$(mktemp --suffix=.png)
rsvg-convert -w 1920 -h 1080 -o "$tmp" "$src/wallpapers/01-dos-midnight.svg"
sudo install -Dm644 "$tmp" /usr/share/dos/wallpapers/login.png
rm -f "$tmp"
for a in "$src"/applications/*.desktop; do
  dos_file "$files/applications/$(basename "$a")" "/usr/share/applications/$(basename "$a")"
done

# Notifications.
install -Dm644 "$src/mako/config" "$HOME/.config/mako/config"

# ---- Login screen ----------------------------------------------------------------------
dos_file "$files/sessions/dos.desktop"  /usr/share/wayland-sessions/dos.desktop
dos_file "$files/greetd/config.toml"    /etc/greetd/config.toml
dos_file "$files/greetd/regreet.toml"   /etc/greetd/regreet.toml
dos_file "$files/greetd/regreet.css"    /etc/greetd/regreet.css
# Pick the DOS session and this user the first time the login screen opens.
state=/var/lib/regreet/state.toml
if ! sudo test -e "$state"; then
  printf 'last_user = "%s"\n\n[user_to_last_sess]\n%s = "DOS"\n' "$(id -un)" "$(id -un)" \
    | sudo install -Dm644 /dev/stdin "$state"
  sudo chown -R greeter:greeter /var/lib/regreet 2>/dev/null || true
fi

if [[ $DOS_TEST == 1 ]]; then
  dos_log "DOS_TEST=1: not switching the login to greetd"
else
  sudo systemctl enable NetworkManager.service bluetooth.service
  # The login screen replaces the automatic text login on tty1. It shows from
  # the next boot; a text login stays on Ctrl+Alt+F2 if it ever fails.
  sudo rm -f /etc/systemd/system/getty@tty1.service.d/autologin.conf
  sudo rmdir /etc/systemd/system/getty@tty1.service.d 2>/dev/null || true
  sudo systemctl daemon-reload
  sudo systemctl enable greetd.service
  # Restart the desktop now if sway is running (the new code takes over).
  if [[ -n ${SWAYSOCK:-} ]] && swaymsg -q -t get_version 2>/dev/null; then
    dos-ui quit 2>/dev/null || true
    # Wait for the old copy to let go, so the reload's copy is the one that runs.
    flock -w 10 "${XDG_RUNTIME_DIR:-/tmp}/dos-desktop.lock" true || true
    swaymsg -q reload || dos_warn "sway reload failed; check ~/.config/sway/config"
  fi
fi

dos_done 25-desktop
