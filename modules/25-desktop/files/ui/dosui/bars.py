"""Top bar (DOS menu, app name, status icons, clock) and the bottom taskbar."""
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk, GtkLayerShell as L

from . import apps, sway, system
from .layer import add_class, button, clear, icon, label, make_layer

H = Gtk.Orientation.HORIZONTAL
LOGO = "/usr/share/dos/dos-logo.svg"


def logo(size):
    img = Gtk.Image()
    try:
        img.set_from_pixbuf(GdkPixbuf.Pixbuf.new_from_file_at_size(LOGO, size, size))
    except GLib.Error:
        img.set_from_icon_name("start-here-symbolic", Gtk.IconSize.MENU)
        img.set_pixel_size(size)
    return img


def _x_in_window(widget):
    """The widget's x inside its window (PyGObject returns (x, y) or (ok, x, y))."""
    r = widget.translate_coordinates(widget.get_toplevel(), 0, 0)
    if not r:
        return widget.get_allocation().x
    return r[-2]


def right_edge(widget):
    """Distance from the widget's right edge to the screen's right edge."""
    win = widget.get_toplevel()
    return max(4, win.get_allocated_width() - (_x_in_window(widget) + widget.get_allocated_width()) - 4)


def left_edge(widget):
    return max(4, _x_in_window(widget) - 4)


class TopBar(Gtk.Window):
    def __init__(self, app, monitor):
        super().__init__()
        self.app = app
        self.monitor = monitor
        make_layer(self, L.Layer.TOP, monitor, anchors=("top", "left", "right"), exclusive="auto",
                   namespace="dos-topbar")
        add_class(self, "dos-topbar-window")
        bar = Gtk.Box(orientation=H, spacing=2)
        add_class(bar, "dos-topbar")
        self.add(bar)

        self.dos = button(logo(16), lambda: app.popup("menu", self.monitor, left=left_edge(self.dos)),
                          "dos-bar-button", "dos-logo-button", tooltip="DOS menu")
        bar.pack_start(self.dos, False, False, 0)
        self.app_name = label("Desktop", "dos-app-name")
        bar.pack_start(self.app_name, False, False, 6)

        self.clock = button(label(""), lambda: self._pop("calendar", self.clock), "dos-bar-button", "dos-clock")
        bar.pack_end(self.clock, False, False, 0)
        self.cc = button(icon("view-app-grid-symbolic", 16), lambda: self._pop("control", self.cc),
                         "dos-bar-button", tooltip="Control Centre")
        bar.pack_end(self.cc, False, False, 0)
        self.vol_icon = icon("audio-volume-high-symbolic", 16)
        self.vol = button(self.vol_icon, lambda: self._pop("sound", self.vol), "dos-bar-button",
                          tooltip="Sound")
        self.vol.add_events(Gdk.EventMask.SCROLL_MASK)
        self.vol.connect("scroll-event", self._scroll_volume)
        bar.pack_end(self.vol, False, False, 0)
        self.bt_icon = icon("bluetooth-active-symbolic", 16)
        self.bt = button(self.bt_icon, lambda: self._pop("bluetooth", self.bt), "dos-bar-button",
                         tooltip="Bluetooth")
        bar.pack_end(self.bt, False, False, 0)
        self.wifi_icon = icon("network-wireless-signal-excellent-symbolic", 16)
        self.wifi = button(self.wifi_icon, lambda: self._pop("wifi", self.wifi), "dos-bar-button",
                           tooltip="Wi-Fi")
        bar.pack_end(self.wifi, False, False, 0)
        self.dnd_icon = icon("notifications-disabled-symbolic", 14)
        bar.pack_end(self.dnd_icon, False, False, 4)
        self.dnd_icon.set_no_show_all(True)
        self.show_all()
        self.tick()

    def _pop(self, name, widget):
        self.app.popup(name, self.monitor, right=right_edge(widget))

    def _scroll_volume(self, _w, ev):
        v, _ = self.app.status["volume"]
        up = ev.direction == Gdk.ScrollDirection.UP or (ev.direction == Gdk.ScrollDirection.SMOOTH
                                                        and ev.delta_y < 0)
        v = max(0, min(100, v + (5 if up else -5)))
        system.volume_set(v)
        self.app.status["volume"] = (v, False)
        self.app.update_bars()
        return True

    def tick(self):
        now = GLib.DateTime.new_now_local()
        self.clock.get_child().set_text(now.format("%a %-d %b   %H:%M"))

    def update(self, status, app_name):
        on, ssid, sig = status["wifi"]
        self.wifi_icon.set_from_icon_name(system.wifi_icon(on, ssid, sig), Gtk.IconSize.MENU)
        self.wifi.set_tooltip_text(f"Wi-Fi: {ssid}" if ssid else "Wi-Fi: on, not connected" if on else "Wi-Fi: off")
        avail, powered, conn = status["bt"]
        self.bt.set_visible(avail)
        self.bt_icon.set_from_icon_name("bluetooth-active-symbolic" if powered else "bluetooth-disabled-symbolic",
                                        Gtk.IconSize.MENU)
        self.bt.set_tooltip_text("Bluetooth: " + (", ".join(conn) if conn else "on" if powered else "off"))
        v, muted = status["volume"]
        self.vol_icon.set_from_icon_name(system.volume_icon(v, muted), Gtk.IconSize.MENU)
        self.vol.set_tooltip_text(f"Volume {v}%" + (" (muted)" if muted else ""))
        self.dnd_icon.set_visible(status.get("dnd", False))
        self.app_name.set_text(app_name)


class TaskButton(Gtk.Button):
    def __init__(self, app, view):
        super().__init__()
        self.app = app
        self.view = view
        self.set_relief(Gtk.ReliefStyle.NONE)
        self.set_can_focus(False)
        add_class(self, "dos-task")
        box = Gtk.Box(orientation=H, spacing=8)
        box.pack_start(apps.image(apps.icon_for_window(view["app_id"], view["wm_class"]), 22), False, False, 0)
        name = apps.window_name(view["app_id"], view["wm_class"], view["title"])
        lb = label(name, "dos-task-label")
        lb.set_max_width_chars(14)
        box.pack_start(lb, False, False, 0)
        self.add(box)
        where = sway.screen_label(view["output"] or "") if view["output"] and not view["minimized"] else "Minimized"
        self.set_tooltip_text(f"{view['title'] or name}\n{where}")
        if view["focused"]:
            add_class(self, "focused")
        if view["minimized"]:
            add_class(self, "minimized")
        self.connect("clicked", lambda *_: app.task_click(view))
        self.connect("button-press-event", self._press)

    def _press(self, _w, ev):
        if ev.button == 2:
            sway.command(f"[con_id={self.view['id']}] kill")
            return True
        if ev.button != 3:
            return False
        v = self.view
        menu = Gtk.Menu()
        items = [("Restore" if v["minimized"] else "Minimize", lambda: self.app.task_minimize_toggle(v))]
        others = [o["name"] for o in sway.outputs() if o.get("active") and o["name"] != v["output"]]
        for o in others:
            items.append((f"Move to {sway.screen_label(o).lower()}",
                          lambda o=o: self.app.move_to_output(v, o)))
        items.append(("Close", lambda: sway.command(f"[con_id={v['id']}] kill")))
        for text, fn in items:
            it = Gtk.MenuItem(label=text)
            it.connect("activate", lambda *_, fn=fn: fn())
            menu.append(it)
        menu.show_all()
        menu.attach_to_widget(self, None)
        menu.popup_at_widget(self, Gdk.Gravity.NORTH_WEST, Gdk.Gravity.SOUTH_WEST, ev)
        return True


class TaskBar(Gtk.Window):
    def __init__(self, app, monitor):
        super().__init__()
        self.app = app
        self.monitor = monitor
        make_layer(self, L.Layer.TOP, monitor, anchors=("bottom", "left", "right"), exclusive="auto",
                   namespace="dos-taskbar")
        add_class(self, "dos-topbar-window")
        bar = Gtk.Box(orientation=H, spacing=4)
        add_class(bar, "dos-taskbar")
        self.add(bar)
        start_box = Gtk.Box(orientation=H, spacing=6)
        start_box.pack_start(logo(22), False, False, 0)
        start_box.pack_start(label("Start", "dos-start-label"), False, False, 0)
        self.start = button(start_box, lambda: app.popup("start", self.monitor, left=8), "dos-start",
                            tooltip="Start: all apps and settings")
        bar.pack_start(self.start, False, False, 0)
        self.search = button(icon("system-search-symbolic", 16), lambda: app.popup("start", self.monitor, left=8),
                             "dos-task-icon", tooltip="Search")
        bar.pack_start(self.search, False, False, 0)
        self.mc = button(icon("view-grid-symbolic", 16), lambda: app.overview(), "dos-task-icon",
                         tooltip="Mission Control (Super+Tab)")
        bar.pack_start(self.mc, False, False, 0)
        sep = Gtk.Separator(orientation=Gtk.Orientation.VERTICAL)
        bar.pack_start(sep, False, False, 4)
        self.tasks = Gtk.Box(orientation=H, spacing=4)
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.EXTERNAL, Gtk.PolicyType.NEVER)
        scroll.add(self.tasks)
        bar.pack_start(scroll, True, True, 0)
        self.power = button(icon("system-shutdown-symbolic", 16),
                            lambda: app.popup("power", self.monitor, right=8), "dos-task-icon",
                            tooltip="Sleep, restart, shut down")
        bar.pack_end(self.power, False, False, 0)
        self.desk = button(Gtk.Box(), lambda: app.show_desktop(), "dos-show-desktop",
                           tooltip="Show desktop (Super+D)")
        bar.pack_end(self.desk, False, False, 0)
        self.show_all()

    def update(self, views):
        clear(self.tasks)
        if not views:
            self.tasks.pack_start(label("No open apps — double-click an icon or press Start.", "dos-dim"),
                                  False, False, 6)
        for v in views:
            self.tasks.pack_start(TaskButton(self.app, v), False, False, 0)
        self.tasks.show_all()
