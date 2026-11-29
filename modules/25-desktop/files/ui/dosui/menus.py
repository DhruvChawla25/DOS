"""Dropdowns: Wi-Fi, Bluetooth, Sound, Control Centre, Calendar, DOS menu, Start, Power."""
from gi.repository import GLib, Gtk

from . import apps, system
from .layer import Popup, add_class, button, clear, icon, label, later
from .views import (BluetoothView, PowerView, Slider, SoundView, WifiView, H, V,
                    row_button, section)


class WifiMenu(Popup):
    def build(self):
        self.view = WifiView(self.app)
        return self.view

    def refresh(self):
        self.view.expanded = None
        self.view.status.set_text("")
        self.view.refresh()


class BluetoothMenu(Popup):
    def build(self):
        self.view = BluetoothView(self.app)
        return self.view

    def refresh(self):
        self.view.status.set_text("")
        self.view.refresh()


class SoundMenu(Popup):
    width = 320

    def build(self):
        self.view = SoundView(self.app)
        return self.view

    def refresh(self):
        self.view.refresh()


class CalendarMenu(Popup):
    width = 280

    def build(self):
        box = Gtk.Box(orientation=V, spacing=6)
        self.day = label("", "dos-title")
        self.date = label("", "dos-dim")
        box.pack_start(self.day, False, False, 0)
        box.pack_start(self.date, False, False, 0)
        self.cal = Gtk.Calendar()
        box.pack_start(self.cal, False, False, 4)
        return box

    def refresh(self):
        now = GLib.DateTime.new_now_local()
        self.day.set_text(now.format("%A"))
        self.date.set_text(now.format("%-d %B %Y  ·  %H:%M"))
        self.cal.select_month(now.get_month() - 1, now.get_year())
        self.cal.select_day(now.get_day_of_month())


class Tile(Gtk.Box):
    """A Control Centre toggle tile: round icon, title, subtitle, optional chevron."""

    def __init__(self, icon_name, title, on_toggle, on_more=None):
        super().__init__(orientation=H, spacing=0)
        add_class(self, "dos-tile")
        inner = Gtk.Box(orientation=H, spacing=10)
        self.icon = icon(icon_name, 18)
        bubble = Gtk.Box()
        add_class(bubble, "dos-tile-icon")
        bubble.set_valign(Gtk.Align.CENTER)
        bubble.pack_start(self.icon, True, True, 0)
        inner.pack_start(bubble, False, False, 0)
        col = Gtk.Box(orientation=V)
        col.set_valign(Gtk.Align.CENTER)
        col.pack_start(label(title, "dos-row-title"), False, False, 0)
        self.sub = label("", "dos-row-sub")
        col.pack_start(self.sub, False, False, 0)
        inner.pack_start(col, True, True, 0)
        main = button(inner, on_toggle, "dos-tile-main")
        self.pack_start(main, True, True, 0)
        if on_more:
            self.pack_end(button(icon("go-next-symbolic", 14), on_more, "dos-tile-more",
                                 tooltip="More"), False, False, 0)

    def set(self, on, sub, icon_name=None):
        ctx = self.get_style_context()
        (ctx.add_class if on else ctx.remove_class)("on")
        self.sub.set_text(sub)
        if icon_name:
            self.icon.set_from_icon_name(icon_name, Gtk.IconSize.MENU)


class ControlCentre(Popup):
    width = 360

    def build(self):
        box = Gtk.Box(orientation=V, spacing=10)
        grid = Gtk.Grid(column_spacing=8, row_spacing=8, column_homogeneous=True)
        self.wifi = Tile("network-wireless-signal-excellent-symbolic", "Wi-Fi", self._wifi,
                         lambda: self.app.popup("wifi"))
        self.bt = Tile("bluetooth-active-symbolic", "Bluetooth", self._bt,
                       lambda: self.app.popup("bluetooth"))
        self.dnd = Tile("notifications-disabled-symbolic", "Do Not Disturb", self._dnd)
        self.mirror = Tile("video-joined-displays-symbolic", "Screens", lambda: self.app.settings("displays"))
        grid.attach(self.wifi, 0, 0, 1, 1)
        grid.attach(self.bt, 1, 0, 1, 1)
        grid.attach(self.dnd, 0, 1, 1, 1)
        grid.attach(self.mirror, 1, 1, 1, 1)
        box.pack_start(grid, False, False, 0)

        self.bright_box = Gtk.Box(orientation=V, spacing=4)
        add_class(self.bright_box, "dos-card")
        self.bright_box.pack_start(label("Display", "dos-row-title"), False, False, 0)
        self.bright = Slider("display-brightness-symbolic", system.brightness_set)
        self.bright_box.pack_start(self.bright, False, False, 0)
        box.pack_start(self.bright_box, False, False, 0)

        sound = Gtk.Box(orientation=V, spacing=4)
        add_class(sound, "dos-card")
        top = Gtk.Box(orientation=H)
        top.pack_start(label("Sound", "dos-row-title"), True, True, 0)
        top.pack_end(button(icon("go-next-symbolic", 14), lambda: self.app.popup("sound"), "dos-icon-button",
                            tooltip="Speakers and headphones"), False, False, 0)
        sound.pack_start(top, False, False, 0)
        self.vol = Slider("audio-volume-high-symbolic", self._vol, on_icon=self._mute)
        sound.pack_start(self.vol, False, False, 0)
        box.pack_start(sound, False, False, 0)

        self.media = Gtk.Box(orientation=H, spacing=8)
        add_class(self.media, "dos-card")
        col = Gtk.Box(orientation=V)
        self.m_title = label("", "dos-row-title")
        self.m_artist = label("", "dos-row-sub")
        col.pack_start(self.m_title, False, False, 0)
        col.pack_start(self.m_artist, False, False, 0)
        self.media.pack_start(icon("audio-x-generic-symbolic", 28), False, False, 0)
        self.media.pack_start(col, True, True, 0)
        self.m_play = icon("media-playback-start-symbolic", 18)
        for ic, act in (("media-skip-backward-symbolic", "previous"), (None, "play-pause"),
                        ("media-skip-forward-symbolic", "next")):
            self.media.pack_start(button(self.m_play if ic is None else icon(ic, 18),
                                         lambda a=act: (system.media(a), later(400, self._media)),
                                         "dos-icon-button"), False, False, 0)
        box.pack_start(self.media, False, False, 0)
        self.media.set_no_show_all(True)

        actions = Gtk.Box(orientation=H, spacing=6, homogeneous=True)
        for ic, tip, fn in (
            ("preferences-desktop-wallpaper-symbolic", "Wallpaper", lambda: self.app.settings("wallpaper")),
            ("camera-photo-symbolic", "Screenshot", self._shot),
            ("view-grid-symbolic", "Mission Control", lambda: self.app.overview()),
            ("emblem-system-symbolic", "Settings", lambda: self.app.settings()),
            ("system-lock-screen-symbolic", "Lock", lambda: (self.close(), system.lock())),
            ("system-shutdown-symbolic", "Power", lambda: self.app.popup("power")),
        ):
            b = button(icon(ic, 18), fn, "dos-round", tooltip=tip)
            actions.pack_start(b, False, False, 0)
        box.pack_start(actions, False, False, 2)
        return box

    def _wifi(self):
        on = not self.app.status["wifi"][0]
        system.wifi_set(on, lambda *_: later(1200, self.app.poll_status))
        self.wifi.set(on, "Turning on…" if on else "Off")

    def _bt(self):
        on = not self.app.status["bt"][1]
        system.bt_set(on, lambda *_: later(800, self.app.poll_status))
        self.bt.set(on, "On" if on else "Off")

    def _dnd(self):
        on = "on" not in self.dnd.get_style_context().list_classes()
        system.dnd_set(on)
        self.dnd.set(on, "On" if on else "Off")
        self.app.status["dnd"] = on
        self.app.update_bars()

    def _vol(self, v):
        system.volume_set(v)
        self.vol.set_icon(system.volume_icon(v, False))
        self.app.status["volume"] = (int(v), False)
        self.app.update_bars()

    def _mute(self):
        system.mute_toggle(lambda *_: self.app.poll_status())

    def _shot(self):
        self.close()
        later(350, system.screenshot)

    def _media(self):
        def got(m):
            if not m or not m["title"]:
                self.media.hide()
                return
            self.m_title.set_text(m["title"])
            self.m_artist.set_text(m["artist"] or m["status"])
            self.m_play.set_from_icon_name("media-playback-pause-symbolic" if m["status"] == "Playing"
                                           else "media-playback-start-symbolic", Gtk.IconSize.MENU)
            self.media.set_no_show_all(False)
            self.media.show_all()
        system.media_state(got)

    def refresh(self):
        self.update()
        self.app.poll_status()
        system.brightness_get(self._bright)
        system.dnd_get(lambda on: (self.dnd.set(on, "On" if on else "Off")))
        self._media()

    def _bright(self, pct):
        if pct is None:
            self.bright_box.hide()
            self.bright_box.set_no_show_all(True)
        else:
            self.bright.set_value(pct)

    def update(self):
        """Called whenever the bar status changes."""
        if not self.content:
            return
        s = self.app.status
        on, ssid, sig = s["wifi"]
        self.wifi.set(on, ssid or ("Not connected" if on else "Off"), system.wifi_icon(on, ssid, sig))
        avail, powered, conn = s["bt"]
        self.bt.set(powered, ", ".join(conn) if conn else ("On" if powered else
                                                            "Off" if avail else "Not available"),
                    "bluetooth-active-symbolic" if powered else "bluetooth-disabled-symbolic")
        self.mirror.set(system.display_mode()[0] == "mirror",
                        {"extend": "Extended", "mirror": "Mirrored", "single": "Laptop only",
                         "external": "Monitor only"}.get(system.display_mode()[0], ""))
        v, muted = s["volume"]
        self.vol.set_value(0 if muted else v)
        self.vol.set_icon(system.volume_icon(v, muted))


class DosMenu(Popup):
    """The DOS logo menu at the top left (like the Apple menu)."""
    anchor = ("top", "left")
    width = 240

    def build(self):
        box = Gtk.Box(orientation=V, spacing=1)
        items = [
            ("computer-symbolic", "About DOS", lambda: self.app.settings("about")),
            ("emblem-system-symbolic", "Settings…", lambda: self.app.settings()),
            ("view-grid-symbolic", "Mission Control", lambda: self.app.overview()),
            ("video-joined-displays-symbolic", "Displays…", lambda: self.app.settings("displays")),
            ("preferences-desktop-wallpaper-symbolic", "Wallpaper…", lambda: self.app.settings("wallpaper")),
            ("utilities-terminal-symbolic", "DOS Shell", lambda: (self.close(), system.terminal())),
            None,
            ("weather-clear-night-symbolic", "Sleep", lambda: self._power("sleep")),
            ("system-reboot-symbolic", "Restart", lambda: self._power("restart")),
            ("system-shutdown-symbolic", "Shut Down", lambda: self._power("shutdown")),
            None,
            ("system-lock-screen-symbolic", "Lock Screen", lambda: self._power("lock")),
            ("system-log-out-symbolic", "Log Out", lambda: self._power("logout")),
        ]
        for it in items:
            if it is None:
                box.pack_start(Gtk.Separator(), False, False, 4)
                continue
            ic, text, fn = it
            box.pack_start(row_button(ic, text, None, [], fn), False, False, 0)
        return box

    def _power(self, what):
        self.close()
        system.power(what)


class PowerMenu(Popup):
    anchor = ("bottom", "right")
    width = 220

    def build(self):
        box = Gtk.Box(orientation=V, spacing=4)
        box.pack_start(section("Power"), False, False, 0)
        box.pack_start(PowerView(self.app, on_done=self.close), False, False, 0)
        return box


class StartMenu(Popup):
    """Windows-style Start menu: search, every app, user and power."""
    anchor = ("bottom", "left")
    width = 560

    def build(self):
        box = Gtk.Box(orientation=V, spacing=10)
        self.search = Gtk.SearchEntry()
        self.search.set_placeholder_text("Type to search apps and settings")
        self.search.connect("search-changed", lambda *_: self._fill())
        self.search.connect("activate", lambda *_: self._launch_first())
        box.pack_start(self.search, False, False, 0)
        self.heading = section("All apps")
        box.pack_start(self.heading, False, False, 0)
        self.grid = Gtk.FlowBox()
        self.grid.set_selection_mode(Gtk.SelectionMode.NONE)
        self.grid.set_min_children_per_line(5)
        self.grid.set_max_children_per_line(5)
        self.grid.set_homogeneous(True)
        self.grid.set_row_spacing(4)
        self.grid.set_column_spacing(4)
        self.grid.set_valign(Gtk.Align.START)
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_size_request(-1, 360)
        scroll.add(self.grid)
        box.pack_start(scroll, True, True, 0)

        foot = Gtk.Box(orientation=H, spacing=8)
        add_class(foot, "dos-start-foot")
        user = Gtk.Box(orientation=H, spacing=8)
        user.pack_start(icon("avatar-default-symbolic", 22), False, False, 0)
        name = GLib.get_real_name()
        user.pack_start(label(name if name and name != "Unknown" else GLib.get_user_name(),
                              "dos-row-title"), False, False, 0)
        foot.pack_start(user, False, False, 0)
        self.power = Gtk.Revealer()
        self.power.set_transition_type(Gtk.RevealerTransitionType.SLIDE_LEFT)
        pbox = Gtk.Box(orientation=H, spacing=4)
        for key, text, ic in (("lock", "Lock", "system-lock-screen-symbolic"),
                              ("sleep", "Sleep", "weather-clear-night-symbolic"),
                              ("restart", "Restart", "system-reboot-symbolic"),
                              ("shutdown", "Shut down", "system-shutdown-symbolic")):
            b = Gtk.Box(orientation=H, spacing=4)
            b.pack_start(icon(ic, 14), False, False, 0)
            b.pack_start(label(text), False, False, 0)
            pbox.pack_start(button(b, lambda k=key: (self.close(), system.power(k)), "dos-button"),
                            False, False, 0)
        self.power.add(pbox)
        foot.pack_end(button(icon("system-shutdown-symbolic", 18),
                             lambda: self.power.set_reveal_child(not self.power.get_reveal_child()),
                             "dos-round", tooltip="Power"), False, False, 0)
        foot.pack_end(self.power, False, False, 0)
        foot.pack_end(button(icon("emblem-system-symbolic", 18), lambda: self.app.settings(), "dos-round",
                             tooltip="Settings"), False, False, 0)
        box.pack_start(foot, False, False, 0)
        return box

    def refresh(self):
        apps.refresh_index()
        self.search.set_text("")
        self.power.set_reveal_child(False)
        self._fill()

    def after_show(self):
        later(30, self.search.grab_focus)

    def on_key(self, ev):
        # Typing anywhere goes to the search box.
        if not self.search.has_focus() and ev.string and ev.string.isprintable():
            self.search.grab_focus()
            return self.search.event(ev)
        return False

    def _matches(self):
        q = self.search.get_text().strip().lower()
        items = [("app", a) for a in apps.all_apps()]
        items += [("setting", s) for s in SETTINGS_ITEMS]
        if not q:
            return [i for i in items if i[0] == "app"]
        out = []
        for kind, it in items:
            if kind == "app":
                hay = " ".join(filter(None, [it.get_display_name(), it.get_description() or "",
                                             " ".join(it.get_keywords() if hasattr(it, "get_keywords")
                                                      and it.get_keywords() else [])])).lower()
            else:
                hay = (it[1] + " " + it[3]).lower()
            if q in hay:
                out.append((kind, it))
        out.sort(key=lambda i: not (i[1].get_display_name() if i[0] == "app" else i[1]).lower().startswith(q))
        return out

    def _fill(self):
        clear(self.grid)
        items = self._matches()
        self.heading.set_text("All apps" if not self.search.get_text() else
                              f"{len(items)} result" + ("" if len(items) == 1 else "s"))
        for kind, it in items:
            if kind == "app":
                tile = self._tile(it.get_display_name(), apps.image(it.get_icon(), 40),
                                  lambda a=it: (self.close(), apps.launch(a)), it)
            else:
                key, text, ic, _ = it
                tile = self._tile(text, icon(ic, 32), lambda k=key: self._setting(k))
            self.grid.add(tile)
        self.grid.show_all()

    def _tile(self, text, img, fn, app=None):
        box = Gtk.Box(orientation=V, spacing=4)
        box.pack_start(img, False, False, 0)
        lb = label(text, "dos-tile-label", xalign=0.5)
        lb.set_max_width_chars(11)
        box.pack_start(lb, False, False, 0)
        b = button(box, fn, "dos-app-tile", tooltip=text)
        if app is not None:
            b.connect("button-press-event", lambda w, ev, a=app: self._context(ev, a))
        return b

    def _context(self, ev, app):
        if ev.button != 3:
            return False
        menu = Gtk.Menu()
        pinned = app.get_id() in apps.pins()
        item = Gtk.MenuItem(label="Remove from desktop" if pinned else "Add to desktop")
        item.connect("activate", lambda *_: ((apps.unpin if pinned else apps.pin)(app.get_id()),
                                             self.app.reload_desktops()))
        menu.append(item)
        menu.show_all()
        menu.attach_to_widget(self.grid, None)
        menu.popup_at_pointer(ev)
        return True

    def _launch_first(self):
        items = self._matches()
        if not items:
            return
        kind, it = items[0]
        if kind == "app":
            self.close()
            apps.launch(it)
        else:
            self._setting(it[0])

    def _setting(self, key):
        self.close()
        if key == "overview":
            self.app.overview()
        elif key in ("wifi-menu", "bluetooth-menu", "control"):
            self.app.popup(key.replace("-menu", ""))
        else:
            self.app.settings(key)


SETTINGS_ITEMS = [
    ("wifi", "Wi-Fi", "network-wireless-symbolic", "internet network wireless"),
    ("bluetooth", "Bluetooth", "bluetooth-active-symbolic", "headphones speaker jbl pair"),
    ("sound", "Sound", "audio-speakers-symbolic", "volume speaker output"),
    ("displays", "Displays", "video-joined-displays-symbolic", "monitor hdmi extend mirror resolution screen"),
    ("wallpaper", "Wallpaper", "preferences-desktop-wallpaper-symbolic", "background picture"),
    ("power", "Power", "system-shutdown-symbolic", "sleep restart shut down lock log out"),
    ("about", "About DOS", "computer-symbolic", "version update system"),
    ("overview", "Mission Control", "view-grid-symbolic", "windows screens move"),
    ("control", "Control Centre", "emblem-system-symbolic", "quick settings"),
]

