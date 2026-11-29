"""System backends: Wi-Fi (NetworkManager), Bluetooth (bluez), sound (PipeWire),
brightness, power, displays. Every call runs asynchronously so the UI never waits."""
import json
import os
import re
import shutil
import subprocess

from gi.repository import Gio, GLib

COMMANDS = "/usr/local/share/dos/commands"
CONFIG = os.path.join(GLib.get_user_config_dir(), "dos")


def run(argv, callback=None, stdin=None, limit=10):
    """Run argv; callback(ok, stdout) on the main loop. Missing programs give (False, "").
    Killed after `limit` seconds (bluetoothctl, for one, waits forever without bluetoothd)."""
    if not shutil.which(argv[0]):
        if callback:
            GLib.idle_add(_idle, callback, False, "")
        return
    if limit and shutil.which("timeout"):
        argv = ["timeout", "-k", "2", str(limit), *argv]
    flags = Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE
    if stdin is not None:
        flags |= Gio.SubprocessFlags.STDIN_PIPE
    try:
        proc = Gio.Subprocess.new(argv, flags)
    except GLib.Error:
        if callback:
            GLib.idle_add(_idle, callback, False, "")
        return

    def done(p, res):
        try:
            _, out, _ = p.communicate_utf8_finish(res)
        except GLib.Error:
            out = ""
        if callback:
            callback(p.get_successful(), out or "")

    proc.communicate_utf8_async(stdin, None, done)


def _idle(cb, *args):
    cb(*args)
    return False


def spawn(argv):
    """Start a program detached from this process (through sway when possible)."""
    from . import sway
    cmd = " ".join(GLib.shell_quote(a) for a in argv)
    if not sway.command("exec " + cmd):
        try:
            subprocess.Popen(argv, start_new_session=True,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            pass


def notify(summary, body=""):
    run(["notify-send", "-a", "DOS", summary, body])


def dos_command(name, *args, callback=None):
    path = os.path.join(COMMANDS, name)
    run([path, *args] if os.path.exists(path) else [name, *args], callback)


# ---- Wi-Fi -------------------------------------------------------------------

def _nm_split(line):
    """Split nmcli -t output (':' separated, '\\:' escaped)."""
    return [p.replace("\\:", ":") for p in re.split(r"(?<!\\):", line)]


def wifi_state(callback):
    """callback(enabled, ssid or None, signal 0-100)."""
    def got_radio(ok, out):
        enabled = ok and out.strip() == "enabled"
        if not enabled:
            callback(False, None, 0)
            return

        def got_active(ok2, out2):
            for line in out2.splitlines():
                f = _nm_split(line)
                if len(f) >= 3 and f[0] == "yes":
                    callback(True, f[1], int(f[2] or 0))
                    return
            callback(True, None, 0)
        run(["nmcli", "-t", "-f", "ACTIVE,SSID,SIGNAL", "dev", "wifi", "list", "--rescan", "no"], got_active)
    run(["nmcli", "radio", "wifi"], got_radio)


def wifi_networks(callback, rescan=False):
    """callback(list of {ssid, signal, secure, active, known})."""
    def got_known(ok, known_out):
        known = {_nm_split(l)[0] for l in known_out.splitlines()
                 if l.endswith(":802-11-wireless")}

        def got_list(ok2, out):
            nets = {}
            for line in out.splitlines():
                f = _nm_split(line)
                if len(f) < 4 or not f[1]:
                    continue
                ssid = f[1]
                net = {"ssid": ssid, "active": f[0] == "yes", "signal": int(f[2] or 0),
                       "secure": f[3] not in ("", "--"), "known": ssid in known}
                old = nets.get(ssid)
                if not old or net["active"] or (net["signal"] > old["signal"] and not old["active"]):
                    nets[ssid] = net
            callback(sorted(nets.values(), key=lambda n: (not n["active"], -n["signal"])))
        run(["nmcli", "-t", "-f", "ACTIVE,SSID,SIGNAL,SECURITY", "dev", "wifi", "list",
             "--rescan", "yes" if rescan else "auto"], got_list, limit=25)
    run(["nmcli", "-t", "-f", "NAME,TYPE", "connection", "show"], got_known)


def wifi_set(enabled, callback=None):
    run(["nmcli", "radio", "wifi", "on" if enabled else "off"], callback)


def wifi_connect(ssid, password=None, callback=None):
    argv = ["nmcli", "--wait", "30", "dev", "wifi", "connect", ssid]
    if password:
        argv += ["password", password]
    run(argv, callback, limit=40)


def wifi_connect_known(ssid, callback=None):
    run(["nmcli", "--wait", "30", "connection", "up", "id", ssid], callback, limit=40)


def wifi_disconnect(callback=None):
    def got(ok, out):
        for line in out.splitlines():
            f = _nm_split(line)
            if len(f) >= 3 and f[1] == "wifi" and f[2] == "connected":
                run(["nmcli", "dev", "disconnect", f[0]], callback)
                return
        if callback:
            callback(False, "")
    run(["nmcli", "-t", "-f", "DEVICE,TYPE,STATE", "dev"], got)


def wifi_icon(enabled, ssid, signal):
    if not enabled:
        return "network-wireless-offline-symbolic"
    if not ssid:
        return "network-wireless-no-route-symbolic"
    level = "excellent" if signal > 75 else "good" if signal > 50 else "ok" if signal > 25 else "weak"
    return f"network-wireless-signal-{level}-symbolic"


# ---- Bluetooth -----------------------------------------------------------------

def bt_state(callback):
    """callback(available, powered, list of connected device names)."""
    def got_show(ok, out):
        if not ok or "Controller" not in out:
            callback(False, False, [])
            return
        powered = "Powered: yes" in out

        def got_conn(ok2, out2):
            callback(True, powered, [l.split(" ", 2)[2] for l in out2.splitlines()
                                     if l.startswith("Device ") and len(l.split(" ", 2)) == 3])
        if powered:
            run(["bluetoothctl", "devices", "Connected"], got_conn)
        else:
            callback(True, False, [])
    run(["bluetoothctl", "show"], got_show)


def bt_devices(callback):
    """callback(list of {mac, name, paired, connected, icon})."""
    def got_all(ok, out):
        devs = {}
        for l in out.splitlines():
            p = l.split(" ", 2)
            if len(p) == 3 and p[0] == "Device":
                devs[p[1]] = {"mac": p[1], "name": p[2], "paired": False,
                              "connected": False, "icon": "bluetooth-symbolic"}

        def got_paired(ok2, out2):
            for l in out2.splitlines():
                p = l.split(" ", 2)
                if len(p) == 3 and p[1] in devs:
                    devs[p[1]]["paired"] = True

            def got_conn(ok3, out3):
                for l in out3.splitlines():
                    p = l.split(" ", 2)
                    if len(p) == 3 and p[1] in devs:
                        devs[p[1]]["connected"] = True
                # Hide unnamed scan results (their "name" is just the address).
                items = [d for d in devs.values()
                         if d["paired"] or d["name"].replace("-", ":") != d["mac"]]
                callback(sorted(items, key=lambda d: (not d["connected"], not d["paired"], d["name"].lower())))
            run(["bluetoothctl", "devices", "Connected"], got_conn)
        run(["bluetoothctl", "devices", "Paired"], got_paired)
    run(["bluetoothctl", "devices"], got_all)


def bt_set(powered, callback=None):
    def go(ok, out):
        run(["bluetoothctl", "power", "on" if powered else "off"], callback)
    if powered:
        run(["rfkill", "unblock", "bluetooth"], go)
    else:
        go(True, "")


def bt_scan(seconds=10, callback=None):
    run(["bluetoothctl", "--timeout", str(seconds), "scan", "on"], callback, limit=seconds + 5)


def bt_connect(mac, paired, callback=None):
    """Connect; a new device is paired and trusted first (it reconnects by itself later)."""
    def connect(*_):
        run(["bluetoothctl", "--timeout", "15", "connect", mac], callback, limit=20)

    if paired:
        connect()
        return

    def trusted(ok, out):
        connect()

    def paired_done(ok, out):
        if not ok and "AlreadyExists" not in out:
            if callback:
                callback(False, out)
            return
        run(["bluetoothctl", "trust", mac], trusted)
    run(["bluetoothctl", "--timeout", "25", "pair", mac], paired_done, limit=30)


def bt_disconnect(mac, callback=None):
    run(["bluetoothctl", "disconnect", mac], callback)


def bt_forget(mac, callback=None):
    run(["bluetoothctl", "remove", mac], callback)


# ---- Sound ---------------------------------------------------------------------

def volume_get(callback):
    """callback(volume 0-100, muted)."""
    def got(ok, out):
        m = re.search(r"Volume:\s*([\d.]+)", out)
        callback(round(float(m.group(1)) * 100) if m else 0, "[MUTED]" in out)
    run(["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"], got)


def volume_set(percent):
    run(["wpctl", "set-volume", "-l", "1.0", "@DEFAULT_AUDIO_SINK@", f"{int(percent)}%"])
    if percent > 0:
        run(["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "0"])


def mute_toggle(callback=None):
    run(["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "toggle"], callback)


def volume_icon(volume, muted):
    if muted or volume == 0:
        return "audio-volume-muted-symbolic"
    return ("audio-volume-low-symbolic" if volume < 34 else
            "audio-volume-medium-symbolic" if volume < 67 else "audio-volume-high-symbolic")


def sinks(callback):
    """callback(list of {name, description, default})."""
    def got_default(ok, default):
        default = default.strip()

        def got(ok2, out):
            try:
                items = json.loads(out or "[]")
            except ValueError:
                items = []
            callback([{"name": s.get("name", ""), "description": s.get("description") or s.get("name", ""),
                       "default": s.get("name") == default} for s in items])
        run(["pactl", "--format=json", "list", "sinks"], got)
    run(["pactl", "get-default-sink"], got_default)


def sink_set(name):
    run(["pactl", "set-default-sink", name])


# ---- Brightness ------------------------------------------------------------------

def brightness_get(callback):
    """callback(percent or None when there is no backlight)."""
    def got(ok, out):
        try:
            cur, mx = (int(x) for x in out.split())
            callback(round(cur * 100 / mx) if mx else None)
        except ValueError:
            callback(None)

    def got_cur(ok, cur):
        if not ok:
            callback(None)
            return
        run(["brightnessctl", "max"], lambda ok2, mx: got(ok2, cur.strip() + " " + mx.strip()))
    run(["brightnessctl", "get"], got_cur)


def brightness_set(percent):
    run(["brightnessctl", "-q", "set", f"{max(1, int(percent))}%"])


# ---- Media -------------------------------------------------------------------------

def media_state(callback):
    """callback(None or {status, title, artist})."""
    def got(ok, out):
        if not ok or not out.strip():
            callback(None)
            return
        parts = out.rstrip("\n").split("\t")
        while len(parts) < 3:
            parts.append("")
        callback({"status": parts[0], "title": parts[1], "artist": parts[2]})
    run(["playerctl", "metadata", "--format", "{{status}}\t{{title}}\t{{artist}}"], got)


def media(action):
    run(["playerctl", action])


# ---- Do not disturb (mako) -----------------------------------------------------------

def dnd_get(callback):
    run(["makoctl", "mode"], lambda ok, out: callback("do-not-disturb" in out.split()))


def dnd_set(on):
    run(["makoctl", "mode", "-a" if on else "-r", "do-not-disturb"])


# ---- Power ---------------------------------------------------------------------------

def lock():
    spawn(["/usr/local/bin/dos-lock"])


def power(action):
    """lock, logout, sleep, restart, shutdown."""
    if action == "lock":
        lock()
    elif action == "logout":
        from . import sway
        sway.command("exit")
    elif action == "sleep":
        run(["systemctl", "suspend"])
    elif action == "restart":
        run(["systemctl", "reboot"])
    elif action == "shutdown":
        run(["systemctl", "poweroff"])


def screenshot(area=False):
    spawn(["/usr/local/bin/dos-screenshot"] + (["area"] if area else []))


def terminal(*argv):
    spawn(["foot", "--app-id", "dos-shell", "--", *(argv or ["dos-shell"])] if shutil.which("dos-shell") or argv
          else ["foot"])


# ---- Displays ------------------------------------------------------------------------

def display_mode():
    try:
        with open(os.path.join(CONFIG, "display-mode")) as f:
            return f.read().split()
    except OSError:
        return ["extend", "right"]
