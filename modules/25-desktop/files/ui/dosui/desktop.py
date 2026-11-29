"""The desktop: wallpaper on every screen, icons on the laptop screen."""
import os

from gi.repository import Gdk, GdkPixbuf, GLib, Gtk, GtkLayerShell as L

from . import apps, system
from .layer import add_class, icon, label, make_layer
from .views import current_wallpaper

V = Gtk.Orientation.VERTICAL
CELL_W, CELL_H = 100, 96

# Built-in shortcuts: every DOS feature is one double-click away.
FEATURES = [
    ("wifi", "Wi-Fi", "network-wireless"),
    ("bluetooth", "Bluetooth", "bluetooth"),
    ("control", "Control Centre", "preferences-desktop"),
    ("overview", "Mission Control", "preferences-system-windows"),
    ("displays", "Displays", "preferences-desktop-display"),
    ("wallpaper", "Wallpaper", "preferences-desktop-wallpaper"),
    ("settings", "Settings", "preferences-system"),
    ("start", "All Apps", "view-app-grid"),
    ("power", "Power", "system-shutdown"),
]

_cache = {}


def wallpaper_pixbuf(path, w, h):
    """Scale to cover w×h (cropping the overflow), cached."""
    key = (path, w, h)
    if key in _cache:
        return _cache[key]
    pb = None
    if path:
        try:
            # SVGs render straight at the screen size; pictures load full size.
            src = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, w, h, False) \
                if path.endswith(".svg") else GdkPixbuf.Pixbuf.new_from_file(path)
            sw, sh = src.get_width(), src.get_height()
            scale = max(w / sw, h / sh)
            nw, nh = max(w, int(sw * scale + 0.5)), max(h, int(sh * scale + 0.5))
            scaled = src.scale_simple(nw, nh, GdkPixbuf.InterpType.BILINEAR)
            pb = scaled.new_subpixbuf((nw - w) // 2, (nh - h) // 2, w, h)
        except GLib.Error:
            pb = None
    # One entry per screen size; drop the old picture's entries.
    for k in [k for k in _cache if k[0] != path]:
        del _cache[k]
    _cache[key] = pb
    return pb


def save_lock_image(path):
    """A PNG copy of the wallpaper for the lock screen (swaylock)."""
    cache = os.path.join(GLib.get_user_cache_dir(), "dos")
    os.makedirs(cache, exist_ok=True)
    try:
        pb = wallpaper_pixbuf(path, 1920, 1080)
        if pb:
            pb.savev(os.path.join(cache, "lock.png"), "png", [], [])
    except GLib.Error:
        pass


def themed(names, size):
    theme = Gtk.IconTheme.get_default()
    for n in names:
        if theme.has_icon(n):
            img = Gtk.Image.new_from_icon_name(n, Gtk.IconSize.DIALOG)
            img.set_pixel_size(size)
            return img
    return icon(names[-1] + "-symbolic", size)


class DesktopIcon(Gtk.EventBox):
    def __init__(self, desktop, image, text, activate, context=None):
        super().__init__()
        self.desktop = desktop
        self.activate_fn = activate
        self.context = context
        add_class(self, "dos-desk-icon")
        self.set_size_request(CELL_W - 8, CELL_H - 8)
        box = Gtk.Box(orientation=V, spacing=4)
        box.set_halign(Gtk.Align.CENTER)
        box.set_valign(Gtk.Align.START)
        box.pack_start(image, False, False, 2)
        lb = label(text, "dos-desk-label", xalign=0.5, wrap=True)
        lb.set_justify(Gtk.Justification.CENTER)
        lb.set_max_width_chars(11)
        lb.set_lines(2)
        box.pack_start(lb, False, False, 0)
        self.add(box)
        self.set_tooltip_text(f"{text} — double-click to open")
        self.connect("button-press-event", self._press)

    def _press(self, _w, ev):
        if ev.button == 1:
            self.desktop.select(self)
            if ev.type == Gdk.EventType._2BUTTON_PRESS:
                self.activate_fn()
            return True
        if ev.button == 3 and self.context:
            self.desktop.select(self)
            self.context(ev)
            return True
        return False


class Desktop(Gtk.Window):
    def __init__(self, app, monitor, with_icons):
        super().__init__()
        self.app = app
        self.monitor = monitor
        self.with_icons = with_icons
        make_layer(self, L.Layer.BACKGROUND, monitor, anchors=("top", "bottom", "left", "right"),
                   exclusive=-1, namespace="dos-desktop")
        add_class(self, "dos-desktop-window")
        self.overlay = Gtk.Overlay()
        self.area = Gtk.DrawingArea()
        self.area.connect("draw", self._draw)
        self.overlay.add(self.area)
        self.grid = Gtk.Fixed()
        self.overlay.add_overlay(self.grid)
        self.add(self.overlay)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        self.connect("button-press-event", self._press)
        self.selected = None
        self.show_all()
        self.reload()

    def _draw(self, area, cr):
        w, h = area.get_allocated_width(), area.get_allocated_height()
        pb = wallpaper_pixbuf(current_wallpaper(), w, h)
        if pb:
            Gdk.cairo_set_source_pixbuf(cr, pb, 0, 0)
            cr.paint()
        else:
            cr.set_source_rgb(0.07, 0.08, 0.16)
            cr.paint()

    def redraw(self):
        self.area.queue_draw()

    def select(self, widget):
        if self.selected and self.selected is not widget:
            self.selected.get_style_context().remove_class("selected")
        self.selected = widget
        if widget:
            widget.get_style_context().add_class("selected")

    def _press(self, _w, ev):
        self.select(None)
        if ev.button == 3:
            self._desktop_menu(ev)
            return True
        return False

    def _desktop_menu(self, ev):
        menu = Gtk.Menu()
        for text, fn in (("Change wallpaper…", lambda: self.app.settings("wallpaper")),
                         ("Display settings…", lambda: self.app.settings("displays")),
                         ("Open DOS Shell", lambda: system.terminal()),
                         ("Mission Control", lambda: self.app.overview()),
                         ("Settings…", lambda: self.app.settings())):
            it = Gtk.MenuItem(label=text)
            it.connect("activate", lambda *_, fn=fn: fn())
            menu.append(it)
        menu.show_all()
        menu.attach_to_widget(self, None)
        menu.popup_at_pointer(ev)

    def reload(self):
        for c in self.grid.get_children():
            self.grid.remove(c)
            c.destroy()
        self.selected = None
        if not self.with_icons:
            return
        items = []
        for aid in apps.pins():
            app = apps.desktop_app(aid)
            if not app:
                continue
            items.append(DesktopIcon(self, apps.image(app.get_icon(), 48), app.get_display_name(),
                                     lambda a=app: apps.launch(a),
                                     lambda ev, a=aid: self._icon_menu(ev, a)))
        for key, text, ic in FEATURES:
            items.append(DesktopIcon(self, themed([ic, ic + "-symbolic"], 48), text,
                                     lambda k=key: self.app.feature(k)))
        geo = self.monitor.get_geometry()
        top, bottom = 44, 60
        rows = max(1, (geo.height - top - bottom) // CELL_H)
        for i, it in enumerate(items):
            col, row = divmod(i, rows)
            self.grid.put(it, 16 + col * CELL_W, top + row * CELL_H)
        self.grid.show_all()

    def _icon_menu(self, ev, app_id):
        menu = Gtk.Menu()
        app = apps.desktop_app(app_id)
        for text, fn in (("Open", lambda: app and apps.launch(app)),
                         ("Remove from desktop", lambda: (apps.unpin(app_id), self.app.reload_desktops()))):
            it = Gtk.MenuItem(label=text)
            it.connect("activate", lambda *_, fn=fn: fn())
            menu.append(it)
        menu.show_all()
        menu.attach_to_widget(self, None)
        menu.popup_at_pointer(ev)
