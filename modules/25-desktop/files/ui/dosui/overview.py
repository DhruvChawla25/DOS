"""Mission Control: every screen with its windows; click to go, drag or arrow to move."""
import os
import tempfile

from gi.repository import Gdk, GdkPixbuf, GLib, Gtk, GtkLayerShell as L

from . import apps, sway, system
from .layer import add_class, button, clear, icon, label, make_layer

V = Gtk.Orientation.VERTICAL
H = Gtk.Orientation.HORIZONTAL
TARGET = [Gtk.TargetEntry.new("dos/window", Gtk.TargetFlags.SAME_APP, 0)]


class Overview:
    def __init__(self, app):
        self.app = app
        self.win = None
        self.shots = {}
        self.tmp = tempfile.mkdtemp(prefix="dos-mc-")

    def is_open(self):
        return bool(self.win and self.win.get_visible())

    def toggle(self):
        if self.is_open():
            self.close()
        else:
            self.open()

    def open(self):
        self.app.close_popups()
        outs = [o for o in sway.outputs() if o.get("active")]
        self.shots = {}
        pending = [len(outs)]

        def one_done(name, path, ok):
            if ok:
                self.shots[name] = path
            pending[0] -= 1
            if pending[0] <= 0:
                self._show()
        if not outs:
            self._show()
        # Screenshots first, so Mission Control itself isn't in them.
        for o in outs:
            path = os.path.join(self.tmp, o["name"] + ".png")
            system.run(["grim", "-o", o["name"], "-s", "0.25", path],
                       lambda ok, _out, n=o["name"], p=path: one_done(n, p, ok))

    def close(self):
        if self.win:
            self.win.destroy()
            self.win = None

    def _show(self):
        self.close()
        monitor = self.app.focused_monitor()
        self.win = Gtk.Window()
        make_layer(self.win, L.Layer.OVERLAY, monitor, anchors=("top", "bottom", "left", "right"),
                   exclusive=-1, keyboard=True, namespace="dos-overview")
        add_class(self.win, "dos-overview")
        self.win.connect("key-press-event", self._key)
        self.win.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        self.win.connect("button-press-event", lambda w, ev: (self.close() if ev.button == 1 else None, False)[1])
        root = Gtk.Box(orientation=V, spacing=14)
        add_class(root, "dos-overview-root")
        self.win.add(root)
        head = Gtk.Box(orientation=H)
        col = Gtk.Box(orientation=V)
        col.pack_start(label("Mission Control", "dos-big"), False, False, 0)
        col.pack_start(label("Click a window to go to it. Drag it onto the other screen, or use its arrow, "
                             "to move it there. Esc closes.", "dos-dim"), False, False, 0)
        head.pack_start(col, True, True, 0)
        head.pack_end(button(icon("window-close-symbolic", 18), self.close, "dos-round", tooltip="Close (Esc)"),
                      False, False, 0)
        root.pack_start(head, False, False, 0)
        self.columns = Gtk.Box(orientation=H, spacing=18, homogeneous=True)
        root.pack_start(self.columns, True, True, 0)
        self.minimized = Gtk.Box(orientation=H, spacing=8)
        root.pack_start(self.minimized, False, False, 0)
        self._fill()
        self.win.show_all()

    def _fill(self):
        clear(self.columns)
        clear(self.minimized)
        outs = [o for o in sway.outputs() if o.get("active")]
        outs.sort(key=lambda o: (o["rect"]["x"], o["rect"]["y"]))
        views = sway.views()
        for o in outs:
            self.columns.pack_start(self._column(o, outs, [v for v in views if v["output"] == o["name"]
                                                           and not v["minimized"]]), True, True, 0)
        mins = [v for v in views if v["minimized"]]
        if mins:
            self.minimized.pack_start(label("Minimized:", "dos-section"), False, False, 0)
            for v in mins:
                self.minimized.pack_start(self._card(v, outs, small=True), False, False, 0)
        self.columns.show_all()
        self.minimized.show_all()

    def _column(self, out, outs, views):
        col = Gtk.Box(orientation=V, spacing=8)
        add_class(col, "dos-mc-column")
        if out.get("focused"):
            add_class(col, "focused")
        mode = out.get("current_mode") or {}
        title = Gtk.Box(orientation=H, spacing=8)
        title.pack_start(icon("computer-symbolic" if sway.is_panel(out["name"]) else "video-display-symbolic", 18),
                         False, False, 0)
        title.pack_start(label(sway.screen_label(out["name"]), "dos-title"), False, False, 0)
        if mode:
            title.pack_start(label(f"{mode.get('width')} × {mode.get('height')}", "dos-dim"), False, False, 0)
        col.pack_start(title, False, False, 0)
        shot = self.shots.get(out["name"])
        if shot:
            try:
                pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(shot, 420, 236, True)
                img = Gtk.Image.new_from_pixbuf(pb)
                add_class(img, "dos-mc-shot")
                col.pack_start(img, False, False, 0)
            except GLib.Error:
                pass
        if not views:
            col.pack_start(label("No windows on this screen.", "dos-dim", xalign=0.5), False, False, 10)
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        lst = Gtk.Box(orientation=V, spacing=6)
        for v in views:
            lst.pack_start(self._card(v, outs), False, False, 0)
        scroll.add(lst)
        col.pack_start(scroll, True, True, 0)
        if len(outs) == 1:
            col.pack_start(label("Connect a monitor to move windows between screens.", "dos-dim", xalign=0.5),
                           False, False, 4)
        # Drop target: the whole column.
        col.drag_dest_set(Gtk.DestDefaults.ALL, TARGET, Gdk.DragAction.MOVE)
        col.connect("drag-data-received", lambda w, ctx, x, y, data, info, t, name=out["name"]:
                    self._dropped(data.get_text(), name))
        ev = Gtk.EventBox()
        ev.add(col)
        return ev

    def _card(self, v, outs, small=False):
        box = Gtk.Box(orientation=H, spacing=10)
        add_class(box, "dos-mc-card")
        if v["focused"]:
            add_class(box, "focused")
        box.pack_start(apps.image(apps.icon_for_window(v["app_id"], v["wm_class"]), 28 if small else 36),
                       False, False, 0)
        text = Gtk.Box(orientation=V)
        text.set_valign(Gtk.Align.CENTER)
        text.pack_start(label(apps.window_name(v["app_id"], v["wm_class"], v["title"]), "dos-row-title"),
                        False, False, 0)
        if not small:
            sub = label(v["title"], "dos-row-sub")
            sub.set_max_width_chars(36)
            text.pack_start(sub, False, False, 0)
        box.pack_start(text, True, True, 0)
        if not v["minimized"]:
            for o in outs:
                if o["name"] == v["output"]:
                    continue
                left = o["rect"]["x"] < next((x["rect"]["x"] for x in outs if x["name"] == v["output"]), 0)
                b = button(icon("go-previous-symbolic" if left else "go-next-symbolic", 16),
                           lambda o=o: self._move(v, o["name"]), "dos-round",
                           tooltip=f"Move to the {sway.screen_label(o['name']).lower()}")
                box.pack_end(b, False, False, 0)
            box.pack_end(button(icon("window-minimize-symbolic", 14), lambda: self._minimize(v), "dos-round",
                                tooltip="Minimize"), False, False, 0)
        box.pack_end(button(icon("window-close-symbolic", 14), lambda: self._close_window(v), "dos-round",
                            tooltip="Close this window"), False, False, 0)
        b = button(box, lambda: self._go(v), "dos-mc-button")
        b.drag_source_set(Gdk.ModifierType.BUTTON1_MASK, TARGET, Gdk.DragAction.MOVE)
        b.connect("drag-data-get", lambda w, ctx, data, info, t: data.set_text(str(v["id"]), -1))
        b.connect("drag-begin", lambda w, ctx: Gtk.drag_set_icon_name(ctx, "view-grid-symbolic", 0, 0))
        return b

    def _go(self, v):
        self.close()
        if v["minimized"]:
            self.app.task_click(v)
        else:
            sway.command(f"[con_id={v['id']}] focus")

    def _move(self, v, out):
        self.app.move_to_output(v, out, follow=False)
        GLib.timeout_add(150, lambda: (self._fill(), False)[1])

    def _dropped(self, con_id, out):
        try:
            cid = int(con_id)
        except (TypeError, ValueError):
            return
        v = next((x for x in sway.views() if x["id"] == cid), None)
        if v and v["output"] != out:
            self._move(v, out)

    def _minimize(self, v):
        sway.command(f"[con_id={v['id']}] move scratchpad")
        GLib.timeout_add(150, lambda: (self._fill(), False)[1])

    def _close_window(self, v):
        sway.command(f"[con_id={v['id']}] kill")
        GLib.timeout_add(300, lambda: (self._fill(), False)[1])

    def _key(self, _w, ev):
        if ev.keyval in (Gdk.KEY_Escape, Gdk.KEY_Super_L, Gdk.KEY_F3) or \
                (ev.keyval == Gdk.KEY_Tab and ev.state & Gdk.ModifierType.MOD4_MASK):
            self.close()
            return True
        return False
