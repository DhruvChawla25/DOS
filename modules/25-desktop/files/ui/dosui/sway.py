"""Minimal sway IPC client (i3-ipc framing), no dependencies."""
import json
import os
import socket
import struct
import threading

from gi.repository import GLib

MAGIC = b"i3-ipc"
HEADER = struct.Struct("=6sII")
RUN_COMMAND, GET_WORKSPACES, SUBSCRIBE, GET_OUTPUTS, GET_TREE = 0, 1, 2, 3, 4


def _sock_path():
    return os.environ.get("SWAYSOCK", "")


def _recv_exact(s, n):
    buf = b""
    while len(buf) < n:
        chunk = s.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("sway closed the IPC socket")
        buf += chunk
    return buf


def _request(kind, payload=""):
    data = payload.encode()
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
        s.settimeout(3)
        s.connect(_sock_path())
        s.sendall(HEADER.pack(MAGIC, len(data), kind) + data)
        _, length, _ = HEADER.unpack(_recv_exact(s, HEADER.size))
        return json.loads(_recv_exact(s, length))


def available():
    try:
        _request(GET_WORKSPACES)
        return True
    except (OSError, ValueError):
        return False


def command(cmd):
    """Run a sway command; returns True if every part succeeded."""
    try:
        res = _request(RUN_COMMAND, cmd)
        return all(r.get("success") for r in res)
    except (OSError, ValueError):
        return False


def tree():
    try:
        return _request(GET_TREE)
    except (OSError, ValueError):
        return {}


def outputs():
    try:
        return _request(GET_OUTPUTS)
    except (OSError, ValueError):
        return []


def workspaces():
    try:
        return _request(GET_WORKSPACES)
    except (OSError, ValueError):
        return []


def focused_output():
    for o in outputs():
        if o.get("focused"):
            return o.get("name")
    return None


def is_panel(name):
    return name.startswith(("eDP", "LVDS", "DSI"))


def screen_label(name):
    return "Laptop screen" if is_panel(name) else "Monitor"


def views(node=None, output=None, workspace=None, out=None):
    """Every app window: dicts with id, app_id, title, output, workspace,
    focused, minimized (in the scratchpad), fullscreen, pid."""
    if out is None:
        out = []
        node = tree()
    t = node.get("type")
    if t == "output":
        output = node.get("name")
    elif t == "workspace":
        workspace = node.get("name")
    is_view = t in ("con", "floating_con") and node.get("pid") and not node.get("nodes")
    if is_view:
        props = node.get("window_properties") or {}
        out.append({
            "id": node["id"],
            "app_id": node.get("app_id") or props.get("class") or "",
            "wm_class": props.get("class") or "",
            "title": node.get("name") or "",
            "output": output,
            "workspace": workspace,
            "focused": bool(node.get("focused")),
            "minimized": workspace == "__i3_scratch",
            "fullscreen": bool(node.get("fullscreen_mode")),
            "pid": node.get("pid"),
        })
    for child in node.get("nodes", []) + node.get("floating_nodes", []):
        views(child, output, workspace, out)
    return out


class Events:
    """Subscribes to sway events on a background thread and calls
    callback(event_type, payload) on the GTK main loop."""

    TYPES = {0x80000000: "workspace", 0x80000001: "output", 0x80000003: "window"}

    def __init__(self, callback):
        self.callback = callback
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        while True:
            try:
                with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
                    s.connect(_sock_path())
                    data = json.dumps(["workspace", "output", "window"]).encode()
                    s.sendall(HEADER.pack(MAGIC, len(data), SUBSCRIBE) + data)
                    while True:
                        _, length, kind = HEADER.unpack(_recv_exact(s, HEADER.size))
                        payload = json.loads(_recv_exact(s, length))
                        name = self.TYPES.get(kind)
                        if name:
                            GLib.idle_add(self.callback, name, payload)
            except (OSError, ValueError, ConnectionError):
                pass
            threading.Event().wait(2)
