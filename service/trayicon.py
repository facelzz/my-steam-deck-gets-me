#!/usr/bin/env python3
"""The menu-bar icon (Desktop Mode): shows that the voice app is there; its menu pauses, restarts or quits it.

A small program of its own (user service "<folder name>-icon", started with KDE's desktop; Game Mode has no menu bar
and it does not run there). The voice app does not need it. It never polls: systemd tells it when the app starts,
stops or fails, and what the app is doing right now is looked up when the menu opens.

  the icon as it is = the app is on     grey = paused or quit     red mark = it stopped by itself
Menu: what it is doing now, Pause / Resume, Restart, How it works (the website), Show the log, Uninstall (the
uninstaller's own window asks "are you sure?" first: uninstall.sh --window), and last Quit (the app and this icon;
both are back when the Deck restarts, or from "My Steam Deck Gets Me" in the app menu).

Options: --unit NAME (the app's service; default: this folder's name), --check (print the state and exit),
--opener PROGRAM (what opens the website and the log; default xdg-open; the test passes a stand-in).
A copy of this folder without uninstall.sh (the development copy) has an Uninstall entry that does nothing.
The unit file and the app-menu entry are written by service/desktop.py.
"""

import argparse
import asyncio
import os
import struct
import subprocess
import sys
import zlib
from pathlib import Path

from dbus_next import Message, MessageType, PropertyAccess, Variant
from dbus_next.aio import MessageBus
from dbus_next.service import ServiceInterface, dbus_property, method, signal

ROOT = Path(__file__).resolve().parent.parent
ICONS = ROOT / "service/icons"
NAME = "My Steam Deck Gets Me"
GUIDE = "https://yerenutku.github.io/my-steam-deck-gets-me/"
SIZES = (22, 32, 48, 64)
WATCHER = "org.kde.StatusNotifierWatcher"
TIPS = {"on": "On", "paused": "Paused", "problem": "It stopped by itself"}


def png_argb(path):
    """(width, height, the pixels as ARGB bytes) of an 8-bit RGBA PNG: the form the menu bar takes pictures in."""
    data = Path(path).read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"{path}: not a PNG")
    pos, packed, w, h = 8, b"", 0, 0
    while pos < len(data):
        n, kind = struct.unpack(">I4s", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + n]
        if kind == b"IHDR":
            w, h, depth, colour, _, _, interlace = struct.unpack(">IIBBBBB", body)
            if (depth, colour, interlace) != (8, 6, 0):
                raise ValueError(f"{path}: only plain 8-bit RGBA")
        elif kind == b"IDAT":
            packed += body
        pos += n + 12
    raw, stride, out, prev = zlib.decompress(packed), w * 4, bytearray(), bytearray(w * 4)
    for y in range(h):
        start = y * (stride + 1)
        kind, line = raw[start], bytearray(raw[start + 1:start + 1 + stride])
        for i in range(stride):
            a = line[i - 4] if i >= 4 else 0
            b = prev[i]
            c = prev[i - 4] if i >= 4 else 0
            if kind == 1:
                line[i] = (line[i] + a) & 255
            elif kind == 2:
                line[i] = (line[i] + b) & 255
            elif kind == 3:
                line[i] = (line[i] + (a + b) // 2) & 255
            elif kind == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                line[i] = (line[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        prev = line
        for x in range(0, stride, 4):
            out += bytes((line[x + 3], line[x], line[x + 1], line[x + 2]))
    return w, h, bytes(out)


def pictures(state):
    out = []
    for s in SIZES:
        try:
            out.append(list(png_argb(ICONS / f"{state}-{s}.png")))
        except (OSError, ValueError, zlib.error, struct.error):
            pass
    return out


def app_state(unit):
    """on / paused / problem, as systemd sees the app's service."""
    out = subprocess.run(["systemctl", "--user", "show", unit, "-p", "ActiveState", "-p", "SubState", "--value"],
                         capture_output=True, text=True).stdout.split()
    active, sub = (out + ["", ""])[:2]
    if active == "failed" or sub == "auto-restart":
        return "problem"
    return "on" if active in ("active", "activating", "reloading") else "paused"


def what_now(state):
    """The menu's first line: what the app is doing at this moment."""
    if state == "paused":
        return "Paused: your talk button does nothing"
    if state == "problem":
        return "It stopped by itself: try Restart (the log says why)"
    awake = subprocess.run(["pgrep", "-f", str(ROOT / "service/wowvoice.py")], capture_output=True).returncode == 0
    if not awake:
        return "Asleep until Battle.net or WoW starts"
    try:
        from talkbutton import saved_button
        return f"Listening: hold {saved_button()} in WoW to talk"
    except Exception:
        return "Listening: hold your talk button in WoW to talk"


DESKTOP_KEYS = ("DISPLAY", "WAYLAND_DISPLAY", "XAUTHORITY", "XDG_SESSION_TYPE", "XDG_CURRENT_DESKTOP",
                "XDG_ACTIVATION_TOKEN", "DESKTOP_SESSION")


def desktop_env(show=None):
    """Our own environment plus where the desktop's screen is, as the desktop told systemd. The icon starts a moment
    before the desktop has said so, and its own copy never changes: a program opened with it has no screen to put a
    window on ("Show the log" did nothing; the icon had started 3 s before DISPLAY and WAYLAND_DISPLAY were set)."""
    env = dict(os.environ)
    try:
        out = show() if show else subprocess.run(["systemctl", "--user", "show-environment"], capture_output=True,
                                                 text=True, timeout=3).stdout
    except (OSError, subprocess.TimeoutExpired):
        return env
    for line in out.splitlines():
        key, _, value = line.partition("=")
        if value and not value.startswith("$'") and (key in DESKTOP_KEYS or key.startswith(("QT_", "KDE_"))):
            env[key] = value
    return env


class Item(ServiceInterface):
    """org.kde.StatusNotifierItem: the icon itself."""

    def __init__(self, tray):
        super().__init__("org.kde.StatusNotifierItem")
        self.tray = tray

    @dbus_property(access=PropertyAccess.READ)
    def Category(self) -> "s":
        return "ApplicationStatus"

    @dbus_property(access=PropertyAccess.READ)
    def Id(self) -> "s":
        return "my-steam-deck-gets-me"

    @dbus_property(access=PropertyAccess.READ)
    def Title(self) -> "s":
        return NAME

    @dbus_property(access=PropertyAccess.READ)
    def Status(self) -> "s":
        return "Active"

    @dbus_property(access=PropertyAccess.READ)
    def WindowId(self) -> "i":
        return 0

    @dbus_property(access=PropertyAccess.READ)
    def IconName(self) -> "s":
        return ""

    @dbus_property(access=PropertyAccess.READ)
    def IconPixmap(self) -> "a(iiay)":
        return self.tray.pixmaps

    @dbus_property(access=PropertyAccess.READ)
    def OverlayIconName(self) -> "s":
        return ""

    @dbus_property(access=PropertyAccess.READ)
    def OverlayIconPixmap(self) -> "a(iiay)":
        return []

    @dbus_property(access=PropertyAccess.READ)
    def AttentionIconName(self) -> "s":
        return ""

    @dbus_property(access=PropertyAccess.READ)
    def AttentionIconPixmap(self) -> "a(iiay)":
        return []

    @dbus_property(access=PropertyAccess.READ)
    def AttentionMovieName(self) -> "s":
        return ""

    @dbus_property(access=PropertyAccess.READ)
    def ToolTip(self) -> "(sa(iiay)ss)":
        return ["", [], NAME, TIPS[self.tray.state]]

    @dbus_property(access=PropertyAccess.READ)
    def ItemIsMenu(self) -> "b":
        return True

    @dbus_property(access=PropertyAccess.READ)
    def Menu(self) -> "o":
        return "/MenuBar"

    @dbus_property(access=PropertyAccess.READ)
    def IconThemePath(self) -> "s":
        return ""

    @method()
    def ContextMenu(self, x: "i", y: "i"):
        pass

    @method()
    def Activate(self, x: "i", y: "i"):
        pass

    @method()
    def SecondaryActivate(self, x: "i", y: "i"):
        pass

    @method()
    def Scroll(self, delta: "i", orientation: "s"):
        pass

    @signal()
    def NewIcon(self):
        pass

    @signal()
    def NewToolTip(self):
        pass

    @signal()
    def NewTitle(self):
        pass

    @signal()
    def NewStatus(self) -> "s":
        return "Active"


class Menu(ServiceInterface):
    """com.canonical.dbusmenu: the icon's menu."""

    def __init__(self, tray):
        super().__init__("com.canonical.dbusmenu")
        self.tray = tray
        self.revision = 1

    def props(self, entry):
        ident, label, action = entry
        if label is None:
            return {"type": Variant("s", "separator")}
        return {"label": Variant("s", label), "enabled": Variant("b", action is not None)}

    def node(self, entry):
        return [entry[0], self.props(entry), []]

    @dbus_property(access=PropertyAccess.READ)
    def Version(self) -> "u":
        return 3

    @dbus_property(access=PropertyAccess.READ)
    def TextDirection(self) -> "s":
        return "ltr"

    @dbus_property(access=PropertyAccess.READ)
    def Status(self) -> "s":
        return "normal"

    @dbus_property(access=PropertyAccess.READ)
    def IconThemePath(self) -> "as":
        return []

    @method()
    def GetLayout(self, parent: "i", depth: "i", names: "as") -> "u(ia{sv}av)":
        entries = self.tray.entries()
        if parent == 0:
            children = [Variant("(ia{sv}av)", self.node(e)) for e in entries] if depth != 0 else []
            return [self.revision, [0, {"children-display": Variant("s", "submenu")}, children]]
        for e in entries:
            if e[0] == parent:
                return [self.revision, self.node(e)]
        return [self.revision, [parent, {}, []]]

    @method()
    def GetGroupProperties(self, ids: "ai", names: "as") -> "a(ia{sv})":
        return [[e[0], self.props(e)] for e in self.tray.entries() if not ids or e[0] in ids]

    @method()
    def GetProperty(self, ident: "i", name: "s") -> "v":
        for e in self.tray.entries():
            if e[0] == ident and name in self.props(e):
                return self.props(e)[name]
        return Variant("s", "")

    @method()
    def Event(self, ident: "i", event: "s", data: "v", timestamp: "u"):
        if event == "clicked":
            self.tray.clicked(ident)

    @method()
    def EventGroup(self, events: "a(isvu)") -> "ai":
        for ident, event, _, _ in events:
            if event == "clicked":
                self.tray.clicked(ident)
        return []

    @method()
    def AboutToShow(self, ident: "i") -> "b":
        return self.tray.look_again()

    @method()
    def AboutToShowGroup(self, ids: "ai") -> "aiai":
        return [[0] if self.tray.look_again() else [], []]

    @signal()
    def LayoutUpdated(self) -> "ui":
        return [self.revision, 0]

    @signal()
    def ItemsPropertiesUpdated(self) -> "a(ia{sv})a(ias)":
        return [[], []]

    @signal()
    def ItemActivationRequested(self) -> "iu":
        return [0, 0]


class Tray:
    def __init__(self, unit, log=print, opener="xdg-open"):
        self.unit, self.log, self.opener = unit, log, opener
        self.state = app_state(unit)
        self.line = what_now(self.state)
        self.pixmaps = pictures(self.state)
        self.item, self.menu = Item(self), Menu(self)
        self.done = asyncio.Event()
        self.pending = None

    def entries(self):
        """(id, label or None for a line, what a click does or None)."""
        on = self.state == "on"
        return [(1, self.line, None), (2, None, None),
                (3, "Pause" if on else "Resume", "stop" if on else "start"), (4, "Restart", "restart"), (5, None, None),
                (6, "How it works", "guide"), (7, "Show the log", "log"), (8, None, None),
                (11, "Uninstall ...", "uninstall"), (10, None, None),
                (9, "Quit (until the Deck restarts)", "quit")]            # Quit is the last entry (user's rule)

    def systemctl(self, verb):
        subprocess.Popen(["systemctl", "--user", "--no-block", verb, self.unit],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def open(self, what):
        """A page or a file, in the program the desktop uses for it."""
        try:
            subprocess.Popen([self.opener, str(what)], env=desktop_env(), stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
        except OSError as e:
            self.log(f"could not open {what}: {e}")

    def uninstall(self):
        """Start the uninstaller's window as a job of its own: it stops this icon, and must outlive it."""
        script = ROOT / "uninstall.sh"
        if not script.exists():
            self.log("no uninstall.sh in this folder: nothing done")
            return
        try:
            subprocess.Popen(["systemd-run", "--user", "--collect", "--quiet", "--unit", f"{self.unit}-uninstall",
                              "bash", str(script), "--window"], env=desktop_env(),
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as e:
            self.log(f"could not start the uninstaller: {e}")

    def clicked(self, ident):
        action = {e[0]: e[2] for e in self.entries()}.get(ident)
        self.log(f"menu: {action}")
        if action in ("stop", "start", "restart"):
            self.systemctl(action)
        elif action == "guide":
            self.open(GUIDE)
        elif action == "log":
            self.open(ROOT / ".cache/service.log")
        elif action == "uninstall":
            self.uninstall()
        elif action == "quit":
            self.systemctl("stop")
            self.done.set()

    def look_again(self):
        """Read the app's state; tell the menu bar what changed. True if the menu's text changed."""
        state = app_state(self.unit)
        line = what_now(state)
        if state != self.state:
            self.log(f"the app is {state}")
            self.state, self.pixmaps = state, pictures(state)
            self.item.NewIcon()
            self.item.NewToolTip()
        elif line == self.line:
            return False
        self.line = line
        self.menu.revision += 1
        self.menu.LayoutUpdated()
        return True

    def soon(self):
        """systemd said something about the app: look once, shortly after its last word."""
        loop = asyncio.get_running_loop()
        if self.pending:
            self.pending.cancel()
        self.pending = loop.call_later(0.3, self.look_again)


async def call(bus, destination, path, interface, member, signature="", body=()):
    reply = await bus.call(Message(destination=destination, path=path, interface=interface, member=member,
                                   signature=signature, body=list(body)))
    if reply.message_type == MessageType.ERROR:
        raise RuntimeError(f"{member}: {reply.error_name}")
    return reply.body


async def run(unit, log=print, opener="xdg-open"):
    bus = await MessageBus().connect()
    tray = Tray(unit, log, opener)
    bus.export("/StatusNotifierItem", tray.item)
    bus.export("/MenuBar", tray.menu)
    name = f"org.kde.StatusNotifierItem-{os.getpid()}-1"
    await bus.request_name(name)

    async def register():
        try:
            await call(bus, WATCHER, "/StatusNotifierWatcher", WATCHER, "RegisterStatusNotifierItem", "s", [name])
            log("in the menu bar")
        except RuntimeError as e:                        # no menu bar yet: it is told again when one appears
            log(f"no menu bar yet ({e})")

    dbus = ("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus")
    systemd = ("org.freedesktop.systemd1", "/org/freedesktop/systemd1", "org.freedesktop.systemd1.Manager")
    await call(bus, *systemd, "Subscribe")
    unit_path = (await call(bus, *systemd, "LoadUnit", "s", [unit + ".service"]))[0]
    await call(bus, *dbus, "AddMatch", "s", [f"type='signal',path='{unit_path}',"
                                             "interface='org.freedesktop.DBus.Properties',member='PropertiesChanged'"])
    await call(bus, *dbus, "AddMatch", "s", ["type='signal',interface='org.freedesktop.DBus',"
                                             f"member='NameOwnerChanged',arg0='{WATCHER}'"])

    def heard(msg):
        if msg.message_type != MessageType.SIGNAL:
            return
        if msg.member == "PropertiesChanged" and msg.path == unit_path:
            tray.soon()
        elif msg.member == "NameOwnerChanged" and msg.body and msg.body[0] == WATCHER and msg.body[2]:
            asyncio.ensure_future(register())            # the menu bar (re)started

    bus.add_message_handler(heard)
    await register()
    log(f"watching {unit}: {tray.state}")
    closed = asyncio.ensure_future(bus.wait_for_disconnect())
    quit_ = asyncio.ensure_future(tray.done.wait())
    await asyncio.wait([closed, quit_], return_when=asyncio.FIRST_COMPLETED)
    bus.disconnect()


def main():
    parser = argparse.ArgumentParser(description="The menu-bar icon of My Steam Deck Gets Me.")
    parser.add_argument("--unit", default=ROOT.name, help="the app's user service (default: this folder's name)")
    parser.add_argument("--check", action="store_true", help="print the app's state and exit")
    parser.add_argument("--opener", default="xdg-open", help="the program that opens the website and the log")
    args = parser.parse_args()
    if args.check:
        state = app_state(args.unit)
        print(f"{args.unit}: {state}: {what_now(state)}")
        return
    try:
        asyncio.run(run(args.unit, lambda m: print(m, flush=True), args.opener))
    except (EOFError, ConnectionError, OSError) as e:      # the desktop went away
        print(f"closing: {e!r}", flush=True)


if __name__ == "__main__":
    sys.exit(main())
