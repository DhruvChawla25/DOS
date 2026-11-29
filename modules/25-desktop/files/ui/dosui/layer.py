"""Layer-shell helpers and the dropdown Popup base class."""
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("GtkLayerShell", "0.1")
from gi.repository import Gdk, GLib, Gtk, GtkLayerShell  # noqa: E402

L = GtkLayerShell
EDGES = {"top": L.Edge.TOP, "bottom": L.Edge.BOTTOM, "left": L.Edge.LEFT, "right": L.Edge.RIGHT}


def make_layer(win, layer, monitor=None, anchors=(), margins=None, exclusive=None,
               keyboard=False, namespace="dos"):
    """Turn a Gtk.Window into a transparent layer-shell surface."""
    screen = win.get_screen()
    visual = screen.get_rgba_visual()
    if visual:
        win.set_visual(visual)
    win.set_app_paintable(True)
    L.init_for_window(win)
    L.set_namespace(win, namespace)
    L.set_layer(win, layer)
    if monitor is not None:
        L.set_monitor(win, monitor)
    for e in anchors:
        L.set_anchor(win, EDGES[e], True)
    for e, v in (margins or {}).items():
        L.set_margin(win, EDGES[e], v)
    if exclusive == "auto":
        L.auto_exclusive_zone_enable(win)
    elif exclusive is not None:
        L.set_exclusive_zone(win, exclusive)
    L.set_keyboard_mode(win, L.KeyboardMode.EXCLUSIVE if keyboard else L.KeyboardMode.NONE)
    return win


def clear(box):
    for c in box.get_children():
        box.remove(c)
        c.destroy()


def label(text, *classes, xalign=0.0, wrap=False, ellipsize=True, width=None):
    lb = Gtk.Label(label=text, xalign=xalign)
    if ellipsize and not wrap:
        from gi.repository import Pango
        lb.set_ellipsize(Pango.EllipsizeMode.END)
    if wrap:
        lb.set_line_wrap(True)
    if width:
        lb.set_max_width_chars(width)
    for c in classes:
        lb.get_style_context().add_class(c)
    return lb


def icon(name, size=16):
    img = Gtk.Image.new_from_icon_name(name, Gtk.IconSize.MENU)
    img.set_pixel_size(size)
    return img


def button(child_or_text, on_click=None, *classes, tooltip=None):
    b = Gtk.Button()
    if isinstance(child_or_text, str):
        b.set_label(child_or_text)
    else:
        b.add(child_or_text)
    b.set_relief(Gtk.ReliefStyle.NONE)
    b.set_can_focus(False)
    for c in classes:
        b.get_style_context().add_class(c)
    if tooltip:
        b.set_tooltip_text(tooltip)
    if on_click:
        b.connect("clicked", lambda *_: on_click())
    return b


def add_class(widget, *classes):
    for c in classes:
        widget.get_style_context().add_class(c)
    return widget


def monitor_width(monitor):
    return monitor.get_geometry().width if monitor else 1366


class Popup:
    """A dropdown panel on the overlay layer with a click-away backdrop.

    Subclasses implement build() (returns the content widget, called once) and
    refresh() (called each time the popup opens)."""

    anchor = ("top", "right")
    width = 340
    keyboard = True

    def __init__(self, app):
        self.app = app
        self.monitor = None
        self.win = None
        self.backdrop = None
        self.content = None

    def is_open(self):
        return bool(self.win and self.win.get_visible())

    def _create(self, monitor):
        self.backdrop = Gtk.Window()
        make_layer(self.backdrop, L.Layer.OVERLAY, monitor,
                   anchors=("top", "bottom", "left", "right"), exclusive=-1,
                   namespace="dos-backdrop")
        add_class(self.backdrop, "dos-backdrop")
        self.backdrop.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        self.backdrop.connect("button-press-event", lambda *_: self.close())

        self.win = Gtk.Window()
        make_layer(self.win, L.Layer.OVERLAY, monitor, anchors=self.anchor,
                   exclusive=0, keyboard=self.keyboard, namespace="dos-popup")
        add_class(self.win, "dos-popup-window")
        self.win.connect("key-press-event", self._on_key)
        frame = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        add_class(frame, "dos-panel")
        frame.set_size_request(self.width, -1)
        self.content = self.build()
        frame.pack_start(self.content, True, True, 0)
        self.win.add(frame)
        self.monitor = monitor

    def _on_key(self, _w, ev):
        if ev.keyval == Gdk.KEY_Escape:
            self.close()
            return True
        return self.on_key(ev)

    def on_key(self, ev):
        return False

    def open(self, monitor=None, right=8, left=8, bottom=8, top=6):
        monitor = monitor or self.app.focused_monitor()
        self.app.close_popups(except_=self)
        if self.win is None or monitor != self.monitor:
            self.destroy()
            self._create(monitor)
        L.set_margin(self.win, L.Edge.RIGHT, max(4, right))
        L.set_margin(self.win, L.Edge.LEFT, max(4, left))
        L.set_margin(self.win, L.Edge.BOTTOM, bottom)
        L.set_margin(self.win, L.Edge.TOP, top)
        self.refresh()
        self.backdrop.show_all()
        self.win.show_all()
        self.after_show()

    def after_show(self):
        pass

    def close(self):
        if self.win:
            self.win.hide()
        if self.backdrop:
            self.backdrop.hide()
        self.on_close()

    def on_close(self):
        pass

    def toggle(self, monitor=None, **kw):
        if self.is_open():
            self.close()
        else:
            self.open(monitor, **kw)

    def destroy(self):
        for w in (self.win, self.backdrop):
            if w:
                w.destroy()
        self.win = self.backdrop = self.content = None

    def build(self):
        raise NotImplementedError

    def refresh(self):
        pass


def later(ms, fn, *args):
    def run():
        fn(*args)
        return False
    return GLib.timeout_add(ms, run)
