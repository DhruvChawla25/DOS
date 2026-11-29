"""The Settings window: one place for every DOS setting."""
from gi.repository import Gtk

from .layer import add_class, icon, label
from .views import (AboutView, BluetoothView, DisplaysView, PowerView, SoundView, WallpaperView,
                    WifiView, header, H, V)

PAGES = [
    ("wifi", "Wi-Fi", "network-wireless-symbolic"),
    ("bluetooth", "Bluetooth", "bluetooth-active-symbolic"),
    ("sound", "Sound", "audio-speakers-symbolic"),
    ("displays", "Displays", "video-joined-displays-symbolic"),
    ("wallpaper", "Wallpaper", "preferences-desktop-wallpaper-symbolic"),
    ("power", "Power", "system-shutdown-symbolic"),
    ("keys", "Keyboard shortcuts", "input-keyboard-symbolic"),
    ("about", "About DOS", "computer-symbolic"),
]

SHORTCUTS = [
    ("Super + Space", "Start menu and search"),
    ("Super + Tab", "Mission Control: see and move windows between screens"),
    ("Super + A", "Control Centre"),
    ("Super + P", "Displays: extend, mirror, one screen"),
    ("Super + D", "Show the desktop"),
    ("Super + M", "Minimize the window"),
    ("Super + Q", "Close the window"),
    ("Super + Shift + ← / →", "Move the window to the other screen"),
    ("Super + ← / →", "Go to the other screen"),
    ("Super + F", "Full screen on / off"),
    ("Super + Enter", "DOS Shell"),
    ("Super + E", "Files"),
    ("Super + L", "Lock"),
    ("Super + X", "Power menu"),
    ("Print Screen", "Screenshot (Shift: choose an area)"),
]


class PowerPage(Gtk.Box):
    def __init__(self, app):
        super().__init__(orientation=V, spacing=10)
        self.pack_start(header("Power"), False, False, 0)
        self.pack_start(label("The screen turns off after 10 minutes without use. "
                              "Sleep locks the screen first.", "dos-dim", wrap=True), False, False, 0)
        self.pack_start(PowerView(app), False, False, 0)

    def refresh(self):
        pass


class KeysPage(Gtk.Box):
    def __init__(self, app):
        super().__init__(orientation=V, spacing=10)
        self.pack_start(header("Keyboard shortcuts"), False, False, 0)
        grid = Gtk.Grid(column_spacing=24, row_spacing=8)
        for i, (k, v) in enumerate(SHORTCUTS):
            grid.attach(label(k, "dos-key"), 0, i, 1, 1)
            grid.attach(label(v, "dos-row-title"), 1, i, 1, 1)
        self.pack_start(grid, False, False, 0)
        self.pack_start(label("Super is the Windows key.", "dos-dim"), False, False, 0)

    def refresh(self):
        pass


class Settings(Gtk.Window):
    def __init__(self, app):
        super().__init__(title="DOS Settings")
        self.app = app
        self.set_default_size(860, 560)
        self.set_icon_name("preferences-system")
        add_class(self, "dos-settings")
        self.connect("delete-event", lambda *_: self.hide() or True)
        paned = Gtk.Box(orientation=H)
        self.add(paned)
        self.side = Gtk.ListBox()
        add_class(self.side, "dos-sidebar")
        self.side.set_size_request(220, -1)
        self.side.connect("row-selected", self._selected)
        paned.pack_start(self.side, False, False, 0)
        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.pages = {}
        makers = {"wifi": lambda: WifiView(app, compact=False),
                  "bluetooth": lambda: BluetoothView(app, compact=False),
                  "sound": lambda: SoundView(app, compact=False),
                  "displays": lambda: DisplaysView(app), "wallpaper": lambda: WallpaperView(app),
                  "power": lambda: PowerPage(app), "keys": lambda: KeysPage(app),
                  "about": lambda: AboutView(app)}
        for key, text, ic in PAGES:
            row = Gtk.ListBoxRow()
            row.key = key
            box = Gtk.Box(orientation=H, spacing=10)
            add_class(box, "dos-side-row")
            box.pack_start(icon(ic, 16), False, False, 0)
            box.pack_start(label(text), False, False, 0)
            row.add(box)
            self.side.add(row)
            page = makers[key]()
            add_class(page, "dos-page")
            scroll = Gtk.ScrolledWindow()
            scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            scroll.add(page)
            self.stack.add_named(scroll, key)
            self.pages[key] = page
        paned.pack_start(self.stack, True, True, 0)
        self.show_all()

    def _selected(self, _lb, row):
        if row:
            self.stack.set_visible_child_name(row.key)
            self.pages[row.key].refresh()

    def open(self, page=None):
        if page not in self.pages:
            page = self.stack.get_visible_child_name() or "wifi"
        for row in self.side.get_children():
            if row.key == page:
                self.side.select_row(row)
        self.pages[page].refresh()
        self.show_all()
        self.present()
