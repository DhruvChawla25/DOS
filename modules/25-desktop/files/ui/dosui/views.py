"""Panels shared by the dropdowns and the Settings window."""
import os
import socket

from gi.repository import GdkPixbuf, GLib, Gtk, Pango

from . import VERSION, sway, system
from .layer import add_class, button, clear, icon, label, later

V = Gtk.Orientation.VERTICAL
H = Gtk.Orientation.HORIZONTAL


def header(title, switch=None, subtitle=None):
    row = Gtk.Box(orientation=H, spacing=8)
    add_class(row, "dos-header")
    col = Gtk.Box(orientation=V)
    col.pack_start(label(title, "dos-title"), False, False, 0)
    if subtitle is not None:
        col.pack_start(subtitle, False, False, 0)
    row.pack_start(col, True, True, 0)
    if switch:
        switch.set_valign(Gtk.Align.CENTER)
        row.pack_end(switch, False, False, 0)
    return row


def section(text):
    return label(text, "dos-section")


def row_button(icon_name, text, sub=None, trailing=None, on_click=None, active=False):
    """A full-width clickable list row."""
    box = Gtk.Box(orientation=H, spacing=10)
    ic = icon(icon_name, 18)
    add_class(ic, "dos-row-icon")
    box.pack_start(ic, False, False, 0)
    col = Gtk.Box(orientation=V)
    col.set_valign(Gtk.Align.CENTER)
    col.pack_start(label(text, "dos-row-title"), False, False, 0)
    if sub:
        col.pack_start(label(sub, "dos-row-sub"), False, False, 0)
    box.pack_start(col, True, True, 0)
    for t in trailing or []:
        box.pack_end(t, False, False, 0)
    b = button(box, on_click, "dos-row")
    if active:
        add_class(b, "active")
    return b


class Switch(Gtk.Switch):
    """A switch whose programmatic changes don't call the handler."""

    def __init__(self, on_change):
        super().__init__()
        self._quiet = False
        self.connect("notify::active", self._changed)
        self._on_change = on_change

    def _changed(self, *_):
        if not self._quiet:
            self._on_change(self.get_active())

    def set_quiet(self, value):
        self._quiet = True
        self.set_active(value)
        self._quiet = False


class Slider(Gtk.Box):
    """Icon + horizontal scale; on_change(percent) while dragging (throttled)."""

    def __init__(self, icon_name, on_change, on_icon=None):
        super().__init__(orientation=H, spacing=8)
        add_class(self, "dos-slider")
        self.icon = icon(icon_name, 18)
        if on_icon:
            self.pack_start(button(self.icon, on_icon, "dos-icon-button"), False, False, 0)
        else:
            self.pack_start(self.icon, False, False, 0)
        self.scale = Gtk.Scale.new_with_range(H, 0, 100, 1)
        self.scale.set_draw_value(False)
        self.scale.set_hexpand(True)
        self.pack_start(self.scale, True, True, 0)
        self._quiet = False
        self._pending = None
        self._on_change = on_change
        self.scale.connect("value-changed", self._changed)

    def _changed(self, *_):
        if self._quiet:
            return
        if self._pending is None:
            self._pending = GLib.timeout_add(40, self._flush)

    def _flush(self):
        self._pending = None
        self._on_change(self.scale.get_value())
        return False

    def set_value(self, v):
        self._quiet = True
        self.scale.set_value(v)
        self._quiet = False

    def set_icon(self, name):
        self.icon.set_from_icon_name(name, Gtk.IconSize.MENU)


# ---- Wi-Fi ---------------------------------------------------------------------------

class WifiView(Gtk.Box):
    def __init__(self, app, compact=True):
        super().__init__(orientation=V, spacing=6)
        self.app = app
        self.compact = compact
        self.switch = Switch(self._toggle)
        self.state = label("", "dos-row-sub")
        self.pack_start(header("Wi-Fi", self.switch, self.state), False, False, 0)
        self.status = label("", "dos-status", wrap=True)
        self.pack_start(self.status, False, False, 0)
        self.pack_start(section("Networks"), False, False, 0)
        self.list = Gtk.Box(orientation=V, spacing=2)
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_propagate_natural_height(True)
        scroll.set_max_content_height(300 if compact else 420)
        scroll.add(self.list)
        self.pack_start(scroll, True, True, 0)
        foot = Gtk.Box(orientation=H, spacing=6)
        self.spinner = Gtk.Spinner()
        foot.pack_start(button("Scan again", lambda: self.refresh(rescan=True), "dos-link"), False, False, 0)
        foot.pack_start(self.spinner, False, False, 0)
        if compact:
            foot.pack_end(button("Wi-Fi Settings…", lambda: app.settings("wifi"), "dos-link"), False, False, 0)
        self.pack_start(foot, False, False, 0)
        self.expanded = None

    def _toggle(self, on):
        self.status.set_text("Turning Wi-Fi on…" if on else "")
        system.wifi_set(on, lambda *_: later(1500, self.refresh))

    def refresh(self, rescan=False):
        self.spinner.start()

        def got_state(enabled, ssid, signal):
            self.switch.set_quiet(enabled)
            self.state.set_text(("Connected to " + ssid) if ssid else ("On" if enabled else "Off"))
            if not enabled:
                clear(self.list)
                self.list.pack_start(label("Wi-Fi is off.", "dos-dim"), False, False, 4)
                self.list.show_all()
                self.spinner.stop()
                return
            system.wifi_networks(self._show, rescan)
        system.wifi_state(got_state)

    def _show(self, nets):
        self.spinner.stop()
        clear(self.list)
        if not nets:
            self.list.pack_start(label("No networks found. Try “Scan again”.", "dos-dim"), False, False, 4)
        for n in nets:
            self.list.pack_start(self._row(n), False, False, 0)
            if self.expanded == n["ssid"]:
                self.list.pack_start(self._details(n), False, False, 0)
        self.list.show_all()

    def _row(self, n):
        trailing = []
        if n["active"]:
            trailing.append(icon("object-select-symbolic", 16))
        if n["secure"]:
            trailing.append(icon("system-lock-screen-symbolic", 14))
        sub = "Connected" if n["active"] else ("Saved" if n["known"] else None)
        return row_button(system.wifi_icon(True, n["ssid"], n["signal"]), n["ssid"], sub, trailing,
                          lambda: self._click(n), active=n["active"])

    def _click(self, n):
        if n["active"] or (n["secure"] and not n["known"]):
            self.expanded = None if self.expanded == n["ssid"] else n["ssid"]
            self.refresh()
        else:
            self._join(n, None)

    def _details(self, n):
        box = Gtk.Box(orientation=H, spacing=6)
        add_class(box, "dos-inline")
        if n["active"]:
            box.pack_start(label("You're connected.", "dos-dim"), True, True, 0)
            box.pack_end(button("Disconnect", lambda: self._disconnect(), "dos-button"), False, False, 0)
            return box
        entry = Gtk.Entry()
        entry.set_visibility(False)
        entry.set_placeholder_text("Password")
        entry.set_hexpand(True)
        entry.connect("activate", lambda e: self._join(n, e.get_text()))
        box.pack_start(entry, True, True, 0)
        box.pack_end(button("Join", lambda: self._join(n, entry.get_text()), "dos-button", "suggested"),
                     False, False, 0)
        later(50, entry.grab_focus)
        return box

    def _join(self, n, password):
        self.status.set_text(f"Joining {n['ssid']}…")
        self.spinner.start()

        def done(ok, out):
            self.spinner.stop()
            if ok:
                self.status.set_text("")
                self.expanded = None
                system.notify("Wi-Fi", f"Connected to {n['ssid']}")
            else:
                self.status.set_text(f"Couldn't join {n['ssid']}." +
                                     (" Check the password." if n["secure"] else ""))
            self.refresh()
            self.app.poll_status()
        if n["known"] and not password:
            system.wifi_connect_known(n["ssid"], done)
        else:
            system.wifi_connect(n["ssid"], password, done)

    def _disconnect(self):
        self.expanded = None
        system.wifi_disconnect(lambda *_: (self.refresh(), self.app.poll_status()))


# ---- Bluetooth -----------------------------------------------------------------------

class BluetoothView(Gtk.Box):
    def __init__(self, app, compact=True):
        super().__init__(orientation=V, spacing=6)
        self.app = app
        self.switch = Switch(self._toggle)
        self.state = label("", "dos-row-sub")
        self.pack_start(header("Bluetooth", self.switch, self.state), False, False, 0)
        self.status = label("", "dos-status", wrap=True)
        self.pack_start(self.status, False, False, 0)
        self.list = Gtk.Box(orientation=V, spacing=2)
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_propagate_natural_height(True)
        scroll.set_max_content_height(300 if compact else 420)
        scroll.add(self.list)
        self.pack_start(scroll, True, True, 0)
        foot = Gtk.Box(orientation=H, spacing=6)
        self.spinner = Gtk.Spinner()
        self.scan_btn = button("Find new devices", self._scan, "dos-link")
        foot.pack_start(self.scan_btn, False, False, 0)
        foot.pack_start(self.spinner, False, False, 0)
        if compact:
            foot.pack_end(button("Bluetooth Settings…", lambda: app.settings("bluetooth"), "dos-link"),
                          False, False, 0)
        self.pack_start(foot, False, False, 0)
        self.scanning = False

    def _toggle(self, on):
        system.bt_set(on, lambda *_: later(800, self.refresh))

    def refresh(self):
        def got(avail, powered, connected):
            self.switch.set_sensitive(avail)
            self.switch.set_quiet(powered)
            self.scan_btn.set_sensitive(powered and not self.scanning)
            self.state.set_text("No Bluetooth adapter" if not avail else
                                ("Connected: " + ", ".join(connected)) if connected else
                                ("On" if powered else "Off"))
            if not powered:
                clear(self.list)
                self.list.pack_start(label("Bluetooth is off." if avail else
                                           "This computer has no Bluetooth adapter.", "dos-dim"),
                                     False, False, 4)
                self.list.show_all()
                return
            system.bt_devices(self._show)
        system.bt_state(got)

    def _show(self, devs):
        clear(self.list)
        mine = [d for d in devs if d["paired"]]
        other = [d for d in devs if not d["paired"]]
        self.list.pack_start(section("My devices"), False, False, 0)
        if not mine:
            self.list.pack_start(label("No paired devices yet.", "dos-dim"), False, False, 2)
        for d in mine:
            forget = button(icon("edit-delete-symbolic", 14), lambda d=d: self._forget(d),
                            "dos-icon-button", tooltip="Forget this device")
            trailing = [forget] + ([icon("object-select-symbolic", 16)] if d["connected"] else [])
            self.list.pack_start(row_button(
                "audio-headphones-symbolic" if "JBL" in d["name"] or "Head" in d["name"]
                else "bluetooth-active-symbolic",
                d["name"], "Connected" if d["connected"] else "Not connected", trailing,
                lambda d=d: self._click(d), active=d["connected"]), False, False, 0)
        if other or self.scanning:
            self.list.pack_start(section("Other devices"), False, False, 0)
            for d in other:
                self.list.pack_start(row_button("bluetooth-symbolic", d["name"], "Click to pair", [],
                                                lambda d=d: self._click(d)), False, False, 0)
            if self.scanning and not other:
                self.list.pack_start(label("Looking for devices… put yours in pairing mode.", "dos-dim"),
                                     False, False, 2)
        self.list.show_all()

    def _click(self, d):
        self.spinner.start()
        if d["connected"]:
            self.status.set_text(f"Disconnecting {d['name']}…")
            system.bt_disconnect(d["mac"], lambda ok, out: self._done(ok, d, "disconnect"))
        else:
            self.status.set_text(f"Connecting {d['name']}…")
            system.bt_connect(d["mac"], d["paired"], lambda ok, out: self._done(ok, d, "connect"))

    def _done(self, ok, d, what):
        self.spinner.stop()
        if ok:
            self.status.set_text("")
            if what == "connect":
                system.notify("Bluetooth", f"Connected to {d['name']}")
        else:
            self.status.set_text(f"Couldn't {what} {d['name']}. Is it on and nearby?")
        self.refresh()
        self.app.poll_status()

    def _forget(self, d):
        system.bt_forget(d["mac"], lambda *_: self.refresh())

    def _scan(self):
        self.scanning = True
        self.scan_btn.set_sensitive(False)
        self.spinner.start()

        def tick():
            if self.scanning:
                self.refresh()
            return self.scanning

        def done(*_):
            self.scanning = False
            self.spinner.stop()
            self.refresh()
        GLib.timeout_add(2500, tick)
        system.bt_scan(15, done)
        self.refresh()


# ---- Sound ------------------------------------------------------------------------------

class SoundView(Gtk.Box):
    def __init__(self, app, compact=True):
        super().__init__(orientation=V, spacing=6)
        self.app = app
        self.pack_start(header("Sound"), False, False, 0)
        self.slider = Slider("audio-volume-high-symbolic", self._set, on_icon=self._mute)
        self.pack_start(self.slider, False, False, 0)
        self.pack_start(section("Output"), False, False, 0)
        self.list = Gtk.Box(orientation=V, spacing=2)
        self.pack_start(self.list, False, False, 0)
        if compact:
            foot = Gtk.Box(orientation=H)
            foot.pack_end(button("Sound Settings…", lambda: app.settings("sound"), "dos-link"), False, False, 0)
            self.pack_start(foot, False, False, 0)

    def _set(self, v):
        system.volume_set(v)
        self.slider.set_icon(system.volume_icon(v, False))
        self.app.status["volume"] = (int(v), False)
        self.app.update_bars()

    def _mute(self):
        system.mute_toggle(lambda *_: (self.refresh(), self.app.poll_status()))

    def refresh(self):
        def got(v, muted):
            self.slider.set_value(v)
            self.slider.set_icon(system.volume_icon(v, muted))
        system.volume_get(got)
        system.sinks(self._show)

    def _show(self, sinks):
        clear(self.list)
        if not sinks:
            self.list.pack_start(label("No speakers found.", "dos-dim"), False, False, 2)
        for s in sinks:
            name = s["description"]
            ic = ("bluetooth-active-symbolic" if "bluez" in s["name"] else
                  "video-display-symbolic" if "hdmi" in s["name"].lower() else "audio-speakers-symbolic")
            self.list.pack_start(row_button(ic, name, None,
                                            [icon("object-select-symbolic", 16)] if s["default"] else [],
                                            lambda s=s: (system.sink_set(s["name"]), later(300, self.refresh)),
                                            active=s["default"]), False, False, 0)
        self.list.show_all()


# ---- Displays ------------------------------------------------------------------------------

MODES = [
    ("extend", "Extend", "video-joined-displays-symbolic", "Two screens, one big desktop"),
    ("mirror", "Mirror", "video-single-display-symbolic", "Same picture on both"),
    ("single", "Laptop only", "computer-symbolic", "Turn the monitor off"),
    ("external", "Monitor only", "video-display-symbolic", "Turn the laptop screen off"),
]


class DisplaysView(Gtk.Box):
    def __init__(self, app):
        super().__init__(orientation=V, spacing=10)
        self.app = app
        self.pack_start(header("Displays"), False, False, 0)
        self.status = label("", "dos-status", wrap=True)
        self.pack_start(self.status, False, False, 0)
        self.drawing = Gtk.DrawingArea()
        self.drawing.set_size_request(-1, 150)
        self.drawing.connect("draw", self._draw)
        add_class(self.drawing, "dos-display-map")
        self.pack_start(self.drawing, False, False, 0)
        self.modes = Gtk.Box(orientation=H, spacing=8, homogeneous=True)
        self.pack_start(self.modes, False, False, 0)
        self.side_row = Gtk.Box(orientation=H, spacing=8)
        self.side_row.pack_start(label("Monitor position", "dos-row-title"), False, False, 0)
        self.side = Gtk.ComboBoxText()
        for key, text in (("right", "Right of the laptop"), ("left", "Left of the laptop"),
                          ("above", "Above the laptop")):
            self.side.append(key, text)
        self.side.connect("changed", self._side_changed)
        self.side_row.pack_end(self.side, False, False, 0)
        self.pack_start(self.side_row, False, False, 0)
        self.pack_start(section("Resolution"), False, False, 0)
        self.res = Gtk.Box(orientation=V, spacing=6)
        self.pack_start(self.res, False, False, 0)
        self.outs = []
        self._quiet = False

    def refresh(self):
        self.outs = sway.outputs()
        mode, *rest = system.display_mode() + ["right"]
        side = rest[0] if rest else "right"
        has_ext = any(not sway.is_panel(o["name"]) for o in self.outs)
        clear(self.modes)
        for key, text, ic, sub in MODES:
            box = Gtk.Box(orientation=V, spacing=4)
            box.pack_start(icon(ic, 28), False, False, 0)
            box.pack_start(label(text, "dos-row-title", xalign=0.5), False, False, 0)
            box.pack_start(label(sub, "dos-row-sub", xalign=0.5, wrap=True), False, False, 0)
            b = button(box, lambda k=key: self._apply(k), "dos-mode")
            b.set_sensitive(has_ext or key == "single")
            if key == mode and has_ext:
                add_class(b, "active")
            self.modes.pack_start(b, True, True, 0)
        self._quiet = True
        self.side.set_active_id(side if side in ("left", "right", "above") else "right")
        self._quiet = False
        self.side_row.set_visible(has_ext and mode == "extend")
        self.side_row.set_no_show_all(True)
        self.status.set_text("" if has_ext else
                             "Connect a monitor with HDMI to extend or mirror your screen.")
        clear(self.res)
        for o in self.outs:
            if not o.get("active"):
                continue
            row = Gtk.Box(orientation=H, spacing=8)
            row.pack_start(label(sway.screen_label(o["name"]) + f"  ({o.get('model') or o['name']})",
                                 "dos-row-title"), True, True, 0)
            combo = Gtk.ComboBoxText()
            cur = o.get("current_mode") or {}
            seen = set()
            for m in sorted(o.get("modes", []), key=lambda m: (-m["width"], -m["height"], -m["refresh"])):
                key = f"{m['width']}x{m['height']}@{m['refresh'] / 1000:.3f}Hz"
                text = f"{m['width']} × {m['height']}  ({round(m['refresh'] / 1000)} Hz)"
                if text in seen:
                    continue
                seen.add(text)
                combo.append(key, text)
                if (m["width"], m["height"], m["refresh"]) == (cur.get("width"), cur.get("height"),
                                                                cur.get("refresh")):
                    combo.set_active_id(key)
            combo.connect("changed", lambda c, name=o["name"]: self._resolution(name, c.get_active_id()))
            row.pack_end(combo, False, False, 0)
            self.res.pack_start(row, False, False, 0)
        self.show_all()
        self.side_row.set_visible(has_ext and mode == "extend")
        self.drawing.queue_draw()

    def _apply(self, mode, side=None):
        args = [side or self.side.get_active_id() or "right"] if mode == "extend" else []
        self.status.set_text("Applying…")

        def done(ok, out):
            self.status.set_text("" if ok else "That didn't work: " + (out.strip() or "sway refused it"))
            later(400, self.refresh)
        system.dos_command(mode, *args, callback=done)

    def _side_changed(self, combo):
        if not self._quiet:
            self._apply("extend", combo.get_active_id())

    def _resolution(self, name, mode_id):
        if self._quiet or not mode_id:
            return
        sway.command(f"output {name} mode {mode_id}")
        mode = system.display_mode()

        def relayout():
            # A new size moves the screen edges: lay the screens out again.
            if mode[0] == "extend":
                system.dos_command("extend", *mode[1:2])
            self.refresh()
        later(500, relayout)

    def _draw(self, area, cr):
        w, h = area.get_allocated_width(), area.get_allocated_height()
        active = [o for o in self.outs if o.get("active") and o.get("rect")]
        mirrored = system.display_mode()[0] == "mirror"
        if not active:
            return
        x0 = min(o["rect"]["x"] for o in active)
        y0 = min(o["rect"]["y"] for o in active)
        x1 = max(o["rect"]["x"] + o["rect"]["width"] for o in active)
        y1 = max(o["rect"]["y"] + o["rect"]["height"] for o in active)
        scale = min((w - 20) / max(1, x1 - x0), (h - 20) / max(1, y1 - y0))
        ox = (w - (x1 - x0) * scale) / 2
        oy = (h - (y1 - y0) * scale) / 2
        for o in active:
            r = o["rect"]
            x = ox + (r["x"] - x0) * scale
            y = oy + (r["y"] - y0) * scale
            rw, rh = r["width"] * scale - 4, r["height"] * scale - 4
            cr.set_source_rgba(0.04, 0.52, 1.0, 0.85 if o.get("focused") else 0.55)
            _rounded(cr, x + 2, y + 2, rw, rh, 8)
            cr.fill()
            cr.set_source_rgb(1, 1, 1)
            cr.select_font_face("Inter")
            cr.set_font_size(13)
            text = sway.screen_label(o["name"]) + (" (mirrored)" if mirrored and not sway.is_panel(o["name"]) else "")
            ext = cr.text_extents(text)
            cr.move_to(x + 2 + (rw - ext.width) / 2, y + 2 + rh / 2 + 5)
            cr.show_text(text)


def _rounded(cr, x, y, w, h, r):
    import math
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
    cr.close_path()


# ---- Wallpaper --------------------------------------------------------------------------------

WALLPAPER_DIRS = ["/usr/share/dos/wallpapers", os.path.expanduser("~/Pictures/Wallpapers")]


def wallpaper_choices():
    items = []
    for d in WALLPAPER_DIRS:
        try:
            for f in sorted(os.listdir(d)):
                if f.lower().endswith((".png", ".jpg", ".jpeg", ".svg", ".webp")):
                    items.append(os.path.join(d, f))
        except OSError:
            pass
    cur = current_wallpaper()
    if cur and cur not in items and os.path.exists(cur):
        items.append(cur)
    return items


def current_wallpaper():
    try:
        with open(os.path.join(system.CONFIG, "wallpaper")) as f:
            p = f.read().strip()
            if os.path.exists(p):
                return p
    except OSError:
        pass
    default = "/usr/share/dos/wallpapers/01-dos-midnight.svg"
    return default if os.path.exists(default) else ""


class WallpaperView(Gtk.Box):
    def __init__(self, app):
        super().__init__(orientation=V, spacing=10)
        self.app = app
        self.pack_start(header("Wallpaper"), False, False, 0)
        self.flow = Gtk.FlowBox()
        self.flow.set_selection_mode(Gtk.SelectionMode.NONE)
        self.flow.set_max_children_per_line(4)
        self.flow.set_column_spacing(10)
        self.flow.set_row_spacing(10)
        self.pack_start(self.flow, False, False, 0)
        foot = Gtk.Box(orientation=H)
        foot.pack_start(button("Add a picture…", self._add, "dos-button"), False, False, 0)
        self.pack_start(foot, False, False, 0)

    def refresh(self):
        clear(self.flow)
        cur = current_wallpaper()
        for path in wallpaper_choices():
            try:
                pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, 176, 99, False)
            except GLib.Error:
                continue
            img = Gtk.Image.new_from_pixbuf(pb)
            box = Gtk.Box(orientation=V, spacing=4)
            box.pack_start(img, False, False, 0)
            name = os.path.splitext(os.path.basename(path))[0].lstrip("0123456789-").replace("-", " ").title()
            box.pack_start(label(name, "dos-row-sub", xalign=0.5), False, False, 0)
            b = button(box, lambda p=path: self._set(p), "dos-thumb")
            if path == cur:
                add_class(b, "active")
            self.flow.add(b)
        self.flow.show_all()

    def _set(self, path):
        self.app.set_wallpaper(path)
        self.refresh()

    def _add(self):
        dlg = Gtk.FileChooserNative.new("Choose a picture", self.get_toplevel(),
                                        Gtk.FileChooserAction.OPEN, "Use as wallpaper", "Cancel")
        flt = Gtk.FileFilter()
        flt.set_name("Pictures")
        flt.add_mime_type("image/*")
        dlg.add_filter(flt)
        if dlg.run() == Gtk.ResponseType.ACCEPT:
            self._set(dlg.get_filename())
        dlg.destroy()


# ---- Power ------------------------------------------------------------------------------------

POWER = [
    ("lock", "Lock", "system-lock-screen-symbolic"),
    ("logout", "Log out", "system-log-out-symbolic"),
    ("sleep", "Sleep", "weather-clear-night-symbolic"),
    ("restart", "Restart", "system-reboot-symbolic"),
    ("shutdown", "Shut down", "system-shutdown-symbolic"),
]


class PowerView(Gtk.Box):
    def __init__(self, app, on_done=None):
        super().__init__(orientation=V, spacing=2)
        self.app = app
        for key, text, ic in POWER:
            b = row_button(ic, text, None, [], lambda k=key: self._do(k))
            if key == "shutdown":
                add_class(b, "danger")
            self.pack_start(b, False, False, 0)
        self.on_done = on_done

    def _do(self, key):
        if self.on_done:
            self.on_done()
        system.power(key)

    def refresh(self):
        pass


# ---- About -----------------------------------------------------------------------------------

def _read(path, default=""):
    try:
        with open(path) as f:
            return f.read()
    except OSError:
        return default


def about_lines():
    cpu = next((l.split(":", 1)[1].strip() for l in _read("/proc/cpuinfo").splitlines()
                if l.startswith("model name")), "Unknown")
    mem_kb = next((int(l.split()[1]) for l in _read("/proc/meminfo").splitlines()
                   if l.startswith("MemTotal")), 0)
    kernel = os.uname().release
    try:
        st = os.statvfs("/")
        disk = f"{st.f_bavail * st.f_frsize / 1e9:.0f} GB free of {st.f_blocks * st.f_frsize / 1e9:.0f} GB"
    except OSError:
        disk = "Unknown"
    return [("Computer", socket.gethostname()), ("Processor", cpu),
            ("Memory", f"{mem_kb / 1048576:.1f} GB"), ("Disk", disk),
            ("Linux kernel", kernel), ("Desktop", "DOS Desktop " + VERSION)]


class AboutView(Gtk.Box):
    def __init__(self, app):
        super().__init__(orientation=V, spacing=10)
        self.app = app
        logo = Gtk.Image()
        try:
            logo.set_from_pixbuf(GdkPixbuf.Pixbuf.new_from_file_at_size("/usr/share/dos/dos-logo.svg", 72, 72))
        except GLib.Error:
            logo.set_from_icon_name("computer-symbolic", Gtk.IconSize.DIALOG)
        self.pack_start(logo, False, False, 6)
        self.pack_start(label("DOS", "dos-big", xalign=0.5), False, False, 0)
        self.pack_start(label("Dhruv's Operating System", "dos-dim", xalign=0.5), False, False, 0)
        self.grid = Gtk.Grid(column_spacing=16, row_spacing=6)
        self.grid.set_halign(Gtk.Align.CENTER)
        self.pack_start(self.grid, False, False, 8)
        row = Gtk.Box(orientation=H, spacing=8)
        row.set_halign(Gtk.Align.CENTER)
        row.pack_start(button("Update DOS…", lambda: system.terminal("bash", "-lc",
                                                                       "dos-update; echo; read -rp 'Press Enter to close. '"),
                              "dos-button", "suggested"), False, False, 0)
        row.pack_start(button("Open DOS Shell", lambda: system.terminal(), "dos-button"), False, False, 0)
        self.pack_start(row, False, False, 0)

    def refresh(self):
        clear(self.grid)
        for i, (k, v) in enumerate(about_lines()):
            self.grid.attach(label(k, "dos-dim", xalign=1.0), 0, i, 1, 1)
            lb = label(v, "dos-row-title")
            lb.set_ellipsize(Pango.EllipsizeMode.END)
            lb.set_max_width_chars(40)
            self.grid.attach(lb, 1, i, 1, 1)
        self.grid.show_all()
