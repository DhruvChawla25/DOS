"""Installed apps (.desktop files), their icons, and the window → app match."""
import json
import os

from gi.repository import Gio, GLib, Gtk

from . import system

PINS = os.path.join(system.CONFIG, "desktop-apps.json")
# Shown on a fresh desktop, in this order, when installed.
DEFAULT_PINS = [
    "dos-shell.desktop", "dos-files.desktop", "thunar.desktop", "google-chrome.desktop",
    "spotify.desktop", "com.spotify.Client.desktop", "tlauncher.desktop",
    "com.heroicgameslauncher.hgl.desktop", "heroic.desktop",
]

# Helper entries that only clutter the Start menu.
HIDDEN = {
    "org.codeberg.dnkl.foot-server.desktop", "org.codeberg.dnkl.footclient.desktop",
    "org.codeberg.dnkl.foot.desktop", "foot.desktop", "footclient.desktop", "foot-server.desktop",
    "thunar-bulk-rename.desktop", "thunar-settings.desktop", "thunar-volman-settings.desktop",
    "avahi-discover.desktop", "bssh.desktop", "bvnc.desktop", "qv4l2.desktop", "qvidcap.desktop",
    "lstopo.desktop", "cmake-gui.desktop", "jconsole-java-openjdk.desktop", "jshell-java-openjdk.desktop",
    "java-java-openjdk.desktop", "nm-connection-editor.desktop", "electron.desktop",
    "rofi.desktop", "rofi-theme-selector.desktop", "xgps.desktop", "xgpsspeed.desktop",
    "mpv.desktop", "vim.desktop", "nvim.desktop", "htop.desktop", "btop.desktop",
}

_by_id = {}
_by_wmclass = {}


def desktop_app(app_id):
    """The installed app with this .desktop id, or None (PyGObject raises instead)."""
    try:
        return Gio.DesktopAppInfo.new(app_id)
    except TypeError:
        return None


def all_apps():
    """Visible apps sorted by name."""
    apps = [a for a in Gio.AppInfo.get_all() if a.should_show() and a.get_id() not in HIDDEN
            and not (a.get_id() or "").startswith(("java-", "jconsole", "jshell"))]
    apps.sort(key=lambda a: a.get_display_name().lower())
    return apps


def refresh_index():
    _by_id.clear()
    _by_wmclass.clear()
    for a in Gio.AppInfo.get_all():
        aid = (a.get_id() or "").removesuffix(".desktop").lower()
        _by_id[aid] = a
        _by_id[aid.split(".")[-1]] = _by_id.get(aid.split(".")[-1], a)
        wm = a.get_string("StartupWMClass") if isinstance(a, Gio.DesktopAppInfo) else None
        if wm:
            _by_wmclass[wm.lower()] = a
        exe = (a.get_executable() or "").rsplit("/", 1)[-1].lower()
        if exe and exe not in _by_id:
            _by_id[exe] = a


def for_window(app_id, wm_class=""):
    """The app a window belongs to, or None."""
    if not _by_id:
        refresh_index()
    for key in (app_id, wm_class):
        k = (key or "").lower()
        if not k:
            continue
        if k in _by_wmclass:
            return _by_wmclass[k]
        if k in _by_id:
            return _by_id[k]
        if k.split(".")[-1] in _by_id:
            return _by_id[k.split(".")[-1]]
    return None


def window_name(app_id, wm_class, title):
    if app_id == "dos-ui":
        return "Settings"
    app = for_window(app_id, wm_class)
    if app:
        return app.get_display_name()
    if app_id == "dos-shell":
        return "DOS Shell"
    return (app_id or wm_class or title or "App").split(".")[-1].title()


def icon_for_window(app_id, wm_class=""):
    if app_id == "dos-shell":
        return Gio.ThemedIcon.new("utilities-terminal")
    if app_id == "dos-ui":
        return Gio.ThemedIcon.new("preferences-system")
    app = for_window(app_id, wm_class)
    if app and app.get_icon():
        return app.get_icon()
    theme = Gtk.IconTheme.get_default()
    for name in (app_id, (app_id or "").lower(), (wm_class or "").lower()):
        if name and theme.has_icon(name):
            return Gio.ThemedIcon.new(name)
    return Gio.ThemedIcon.new("application-x-executable")


def image(gicon, size):
    img = Gtk.Image.new_from_gicon(gicon or Gio.ThemedIcon.new("application-x-executable"),
                                   Gtk.IconSize.DIALOG)
    img.set_pixel_size(size)
    return img


def launch(app):
    """Launch through sway so the app isn't a child of the desktop process."""
    if app.get_id() and GLib.find_program_in_path("gtk-launch"):
        system.spawn(["gtk-launch", app.get_id()])
    else:
        app.launch([], None)


def pins():
    try:
        with open(PINS) as f:
            ids = json.load(f)
            if isinstance(ids, list):
                return ids
    except (OSError, ValueError):
        pass
    seen, ids = set(), []
    for i in DEFAULT_PINS:
        app = desktop_app(i)
        # One Files and one Spotify even when several are installed.
        if app and app.get_display_name() not in seen:
            seen.add(app.get_display_name())
            ids.append(i)
    return ids


def save_pins(ids):
    os.makedirs(system.CONFIG, exist_ok=True)
    with open(PINS, "w") as f:
        json.dump(ids, f, indent=1)


def pin(app_id):
    ids = pins()
    if app_id not in ids:
        ids.append(app_id)
        save_pins(ids)


def unpin(app_id):
    save_pins([i for i in pins() if i != app_id])
