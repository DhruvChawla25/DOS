"""DOS desktop process: one per session. Commands arrive on a Unix socket from `dos-ui`."""
import os
import signal
import socket
import sys

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GtkLayerShell", "0.1")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

from . import apps, sway, system  # noqa: E402
from .bars import TaskBar, TopBar  # noqa: E402
from .desktop import Desktop, save_lock_image  # noqa: E402
from .menus import (BluetoothMenu, CalendarMenu, ControlCentre, DosMenu, PowerMenu,  # noqa: E402
                    SoundMenu, StartMenu, WifiMenu)
from .overview import Overview  # noqa: E402
from .views import current_wallpaper  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
SOCKET = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or "/tmp", "dos-ui.sock")


class App:
    def __init__(self):
        self.status = {"wifi": (False, None, 0), "bt": (False, False, []), "volume": (0, False), "dnd": False}
        self.screens = {}          # GdkMonitor -> {"top", "task", "desk"}
        self.popups = {"wifi": WifiMenu(self), "bluetooth": BluetoothMenu(self), "sound": SoundMenu(self),
                       "control": ControlCentre(self), "calendar": CalendarMenu(self), "menu": DosMenu(self),
                       "power": PowerMenu(self), "start": StartMenu(self)}
        self.mc = Overview(self)
        self._settings = None
        self._hidden_for_desktop = []
        self._task_pending = None
        self._screens_pending = None
        self._style()
        display = Gdk.Display.get_default()
        display.connect("monitor-added", lambda *_: self.schedule_screens())
        display.connect("monitor-removed", lambda *_: self.schedule_screens())
        self.rebuild_screens()
        sway.Events(self._sway_event)
        self.poll_status()
        GLib.timeout_add_seconds(4, self._poll_tick)
        GLib.timeout_add_seconds(1, self._clock_tick)
        save_lock_image(current_wallpaper())

    # ---- look ---------------------------------------------------------------------
    def _style(self):
        settings = Gtk.Settings.get_default()
        settings.set_property("gtk-application-prefer-dark-theme", True)
        theme = Gtk.IconTheme.get_default()
        if theme.has_icon("papirus") or os.path.isdir("/usr/share/icons/Papirus-Dark"):
            settings.set_property("gtk-icon-theme-name", "Papirus-Dark")
        settings.set_property("gtk-font-name", "Inter 10")
        provider = Gtk.CssProvider()
        provider.load_from_path(os.path.join(HERE, "style.css"))
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    # ---- screens ------------------------------------------------------------------
    def monitors(self):
        d = Gdk.Display.get_default()
        return [d.get_monitor(i) for i in range(d.get_n_monitors())]

    def output_for(self, monitor):
        g = monitor.get_geometry()
        for o in sway.outputs():
            r = o.get("rect") or {}
            if o.get("active") and (r.get("x"), r.get("y")) == (g.x, g.y):
                return o["name"]
        return monitor.get_model() or ""

    def focused_monitor(self):
        mons = self.monitors()
        focused = next((o for o in sway.outputs() if o.get("focused")), None)
        if focused:
            r = focused["rect"]
            for m in mons:
                g = m.get_geometry()
                if (g.x, g.y) == (r["x"], r["y"]):
                    return m
        return mons[0] if mons else None

    def icon_monitor(self, mons):
        """Desktop icons go on the laptop screen (or the only screen)."""
        for m in mons:
            if sway.is_panel(self.output_for(m)):
                return m
        return mons[0] if mons else None

    def schedule_screens(self):
        if self._screens_pending:
            GLib.source_remove(self._screens_pending)
        self._screens_pending = GLib.timeout_add(600, self.rebuild_screens)

    def rebuild_screens(self):
        self._screens_pending = None
        mons = self.monitors()
        for m in list(self.screens):
            if m not in mons:
                for w in self.screens.pop(m).values():
                    w.destroy()
        icons_on = self.icon_monitor(mons)
        for m in mons:
            if m not in self.screens:
                self.screens[m] = {"desk": Desktop(self, m, m == icons_on), "top": TopBar(self, m),
                                   "task": TaskBar(self, m)}
            elif self.screens[m]["desk"].with_icons != (m == icons_on):
                self.screens[m]["desk"].with_icons = m == icons_on
                self.screens[m]["desk"].reload()
        for p in self.popups.values():
            if p.monitor not in mons:
                p.destroy()
        self.update_bars()
        self.update_tasks()
        return False

    def reload_desktops(self):
        for s in self.screens.values():
            s["desk"].reload()

    def set_wallpaper(self, path):
        os.makedirs(system.CONFIG, exist_ok=True)
        with open(os.path.join(system.CONFIG, "wallpaper"), "w") as f:
            f.write(path + "\n")
        for s in self.screens.values():
            s["desk"].redraw()
        GLib.idle_add(lambda: save_lock_image(path) and False)

    # ---- status (Wi-Fi, Bluetooth, volume) -------------------------------------------
    def _poll_tick(self):
        self.poll_status()
        return True

    def _clock_tick(self):
        for s in self.screens.values():
            s["top"].tick()
        return True

    def poll_status(self):
        def wifi(on, ssid, sig):
            self.status["wifi"] = (on, ssid, sig)
            self.update_bars()

        def bt(avail, powered, conn):
            self.status["bt"] = (avail, powered, conn)
            self.update_bars()

        def vol(v, muted):
            self.status["volume"] = (v, muted)
            self.update_bars()
        system.wifi_state(wifi)
        system.bt_state(bt)
        system.volume_get(vol)

    def update_bars(self):
        name = self._focused_app_name()
        for s in self.screens.values():
            s["top"].update(self.status, name)
        cc = self.popups["control"]
        if cc.is_open():
            cc.update()

    def _focused_app_name(self):
        for v in sway.views():
            if v["focused"]:
                return apps.window_name(v["app_id"], v["wm_class"], v["title"])
        return "Desktop"

    # ---- windows and taskbar -----------------------------------------------------------
    def _sway_event(self, kind, payload):
        if kind == "output":
            self.schedule_screens()
        if self._task_pending is None:
            self._task_pending = GLib.timeout_add(60, self.update_tasks)
        return False

    def update_tasks(self):
        self._task_pending = None
        views = [v for v in sway.views() if v["app_id"] not in ("at.yrlf.wl_mirror",)]
        views.sort(key=lambda v: v["id"])
        for s in self.screens.values():
            s["task"].update(views)
        name = next((apps.window_name(v["app_id"], v["wm_class"], v["title"]) for v in views if v["focused"]),
                    "Desktop")
        for s in self.screens.values():
            s["top"].app_name.set_text(name)
        return False

    def task_click(self, v):
        """Windows taskbar behaviour: focused → minimize, minimized → restore, else focus."""
        cid = v["id"]
        if v["minimized"]:
            sway.command(f"[con_id={cid}] scratchpad show; [con_id={cid}] floating disable; [con_id={cid}] focus")
        elif v["focused"]:
            sway.command(f"[con_id={cid}] move scratchpad")
        else:
            sway.command(f"[con_id={cid}] focus")

    def task_minimize_toggle(self, v):
        if v["minimized"]:
            self.task_click(v)
        else:
            sway.command(f"[con_id={v['id']}] move scratchpad")

    def move_to_output(self, v, output, follow=True):
        cid = v["id"]
        full = v["fullscreen"]
        cmd = f"[con_id={cid}] fullscreen disable; " if full else ""
        cmd += f"[con_id={cid}] move container to output {output}"
        if full:
            cmd += f"; [con_id={cid}] fullscreen enable"
        if follow:
            cmd += f"; [con_id={cid}] focus"
        sway.command(cmd)

    def show_desktop(self):
        """Minimize every visible window; press again to bring them back."""
        visible = [v for v in sway.views() if not v["minimized"] and self._on_visible_workspace(v)]
        if visible:
            self._hidden_for_desktop = [v["id"] for v in visible]
            sway.command("; ".join(f"[con_id={v['id']}] move scratchpad" for v in visible))
        elif self._hidden_for_desktop:
            ids = self._hidden_for_desktop
            self._hidden_for_desktop = []
            sway.command("; ".join(f"[con_id={i}] scratchpad show; [con_id={i}] floating disable" for i in ids))

    def _on_visible_workspace(self, v):
        visible = {w["name"] for w in sway.workspaces() if w.get("visible")}
        return v["workspace"] in visible

    def minimize_focused(self):
        sway.command("move scratchpad")

    # ---- popups and windows ---------------------------------------------------------------
    def close_popups(self, except_=None):
        for p in self.popups.values():
            if p is not except_ and p.is_open():
                p.close()

    def popup(self, name, monitor=None, **kw):
        p = self.popups.get(name)
        if not p:
            return
        if not kw:
            # From the keyboard or another menu: put it where it lives on the bar.
            kw = {"left": 8} if p.anchor[1] == "left" else {"right": 8}
        p.toggle(monitor, **kw)

    def overview(self):
        self.close_popups()
        self.mc.toggle()

    def settings(self, page=None):
        self.close_popups()
        if self._settings is None:
            from .settings import Settings
            self._settings = Settings(self)
        self._settings.open(page)

    def feature(self, key):
        if key in ("wifi", "bluetooth", "control", "power", "start"):
            self.popup(key)
        elif key == "overview":
            self.overview()
        elif key == "settings":
            self.settings()
        else:
            self.settings(key)

    # ---- commands ----------------------------------------------------------------------------
    def handle(self, line):
        parts = line.split()
        if not parts:
            return "error: empty command"
        cmd, args = parts[0], parts[1:]
        if cmd in self.popups:
            self.popup(cmd)
        elif cmd in ("overview", "mission-control"):
            self.overview()
        elif cmd == "settings":
            self.settings(args[0] if args else None)
        elif cmd in ("displays", "wallpaper", "about", "sound"):
            self.settings(cmd)
        elif cmd == "show-desktop":
            self.show_desktop()
        elif cmd == "minimize":
            self.minimize_focused()
        elif cmd == "refresh":
            apps.refresh_index()
            self.reload_desktops()
            self.poll_status()
        elif cmd == "close":
            self.close_popups()
            self.mc.close()
        elif cmd == "ping":
            return "pong"
        elif cmd == "quit":
            Gtk.main_quit()
        else:
            return f"error: unknown command {cmd}"
        return "ok"


def serve(app):
    try:
        os.unlink(SOCKET)
    except FileNotFoundError:
        pass
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(SOCKET)
    os.chmod(SOCKET, 0o600)
    srv.listen(8)

    def on_conn(_fd, _cond):
        try:
            conn, _ = srv.accept()
        except OSError:
            return True
        with conn:
            conn.settimeout(1)
            try:
                line = conn.recv(4096).decode(errors="replace").strip()
                reply = app.handle(line)
                conn.sendall((reply + "\n").encode())
            except OSError:
                pass
        return True
    GLib.io_add_watch(srv.fileno(), GLib.PRIORITY_DEFAULT, GLib.IO_IN, on_conn)
    return srv


def already_running():
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(1)
            s.connect(SOCKET)
            s.sendall(b"ping\n")
            return s.recv(16).startswith(b"pong")
    except OSError:
        return False


def main():
    GLib.set_prgname("dos-ui")
    GLib.set_application_name("DOS")
    if already_running():
        print("dos-ui: already running", file=sys.stderr)
        return 0
    if not sway.available():
        print("dos-ui: sway isn't running (SWAYSOCK)", file=sys.stderr)
        return 1
    Gtk.init(sys.argv)
    app = App()
    srv = serve(app)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, Gtk.main_quit)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGINT, Gtk.main_quit)
    Gtk.main()
    srv.close()
    try:
        os.unlink(SOCKET)
    except OSError:
        pass
    return 0
