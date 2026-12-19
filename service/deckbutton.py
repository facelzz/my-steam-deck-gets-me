"""Watch the talk button (and A/B/Y, the right stick) through the controller's raw HID reports (read-only, no root).

Steam keeps working normally: hidraw can be read by several programs at once, and the raw reports come before Steam
Input, so this works whatever the Steam layout does with the buttons.

Two controllers are understood:
- the Steam Deck's own controls (28DE:1205, interface 2): 64-byte reports, report[0:3] == 01 00 09. Byte/bit
  positions from Decktation's deck_hid.py (MIT) and SDL's SteamDeckStatePacket_t.
- the Steam Controller (2026, "Triton"; wired 28DE:1302, Bluetooth 1303, wireless puck 1304/1305): report 0x42 (USB
  and puck) or 0x45 (Bluetooth), a 32-bit button word at bytes 2-5 and the sticks at 10-17. Masks from scdsu-core's
  triton.rs (MIT) and SDL's SDL_hidapi_steam_triton.c; checked on a Steam Machine with the puck, December 2026.
Every matching device is watched at once (a puck has one interface per controller slot; a second puck may only be
charging a controller), and the buttons count from whichever controller sends them.
"""

import glob
import os
import select
import threading
import time

TALK = ("L4", "R4", "L5", "R5")
PAD = ("A", "B", "Y")                      # watched too: the tool must know when the box was sent / dropped; Y: edit

# byte/bit in the Deck's report (View = byte 9 bit 4, Menu = byte 9 bit 6, if ever needed: SDL, checked 2026-11-23)
DECK_BITS = {"L4": (13, 1), "R4": (13, 2), "L5": (9, 7), "R5": (10, 0), "A": (8, 7), "B": (8, 5), "Y": (8, 4)}
# masks on the Steam Controller's button word
TRITON_MASKS = {"A": 0x1, "B": 0x2, "Y": 0x8, "R4": 0x80, "R5": 0x100, "L4": 0x20000, "L5": 0x40000}
TRITON_PIDS = {"00001302", "00001303", "00001304", "00001305"}

BUTTONS = {name: DECK_BITS[name] for name in TALK}     # the talk buttons (other modules check names against it)
STICK_MOVED = 0.2                                      # a stick past this counts as "in use" (picks whose stick wins)


def _i16(report, i):
    return int.from_bytes(report[i:i + 2], "little", signed=True) / 32767


def parse_deck(report):
    """(pressed button names, left stick, right stick) of a Deck report, or None for any other report."""
    if len(report) != 64 or report[0] != 1 or report[1] != 0 or report[2] != 0x09:
        return None
    down = frozenset(n for n, (byte, bit) in DECK_BITS.items() if report[byte] >> bit & 1)
    return down, (_i16(report, 48), _i16(report, 50)), (_i16(report, 52), _i16(report, 54))


def parse_triton(report):
    """Same for a Steam Controller report."""
    if len(report) < 18 or report[0] not in (0x42, 0x45):
        return None
    word = int.from_bytes(report[2:6], "little")
    down = frozenset(n for n, mask in TRITON_MASKS.items() if word & mask)
    return down, (_i16(report, 10), _i16(report, 12)), (_i16(report, 14), _i16(report, 16))


def find_controllers():
    """{hidraw path: parser} for every controller interface we understand."""
    found = {}
    for path in sorted(glob.glob("/dev/hidraw*")):
        try:
            with open(f"/sys/class/hidraw/{os.path.basename(path)}/device/uevent") as f:
                props = dict(line.rstrip().split("=", 1) for line in f if "=" in line)
        except OSError:
            continue
        hid_id = props.get("HID_ID", "").upper()
        if not hid_id.split(":")[1:2] == ["000028DE"]:
            continue
        pid = hid_id.rsplit(":", 1)[-1]
        if pid == "00001205" and props.get("HID_PHYS", "").endswith("/input2"):
            found[path] = parse_deck
        elif pid in TRITON_PIDS:
            found[path] = parse_triton
    return found


def find_deck_hidraw():
    """The first controller found (kept for older callers and quick checks)."""
    return next(iter(find_controllers()), None)


class ButtonWatcher(threading.Thread):
    """Calls on_change(pressed: bool) whenever the chosen button goes down or up, on any watched controller.
    Also keeps the right stick's latest position in self.stick = (x, y), each -1..1, y up = positive, and the left
    one in self.lstick; from the controller whose stick moved last."""

    RESCAN = 3                                 # seconds between looks for controllers that came or went

    def __init__(self, button, on_change, on_pad=None):
        super().__init__(daemon=True)
        self.button = button
        self.on_change = on_change
        self.on_pad = on_pad                   # on_pad("A" / "B" / "Y") when that button goes down
        self.pressed = False
        self.stick = (0.0, 0.0)                # right stick
        self.lstick = (0.0, 0.0)               # left stick
        self.devices = {}                      # path -> [fd, parser, buttons down]
        self._stick_from = None

    def set_button(self, button):
        """Switch the talk button while running (Options ring: R4 <-> L4)."""
        self.button = button
        self.pressed = False

    def _scan(self):
        for path, parser in find_controllers().items():
            if path in self.devices:
                continue
            try:
                fd = os.open(path, os.O_RDWR | os.O_NONBLOCK)    # hid-steam wants read/write even for input
            except OSError:
                continue
            self.devices[path] = [fd, parser, frozenset()]

    def _drop(self, path):
        fd = self.devices.pop(path)[0]
        try:
            os.close(fd)
        except OSError:
            pass
        if self._stick_from == path:
            self._stick_from, self.stick, self.lstick = None, (0.0, 0.0), (0.0, 0.0)
        self._update_pressed()                 # a controller that went away mid-press lets go

    def _update_pressed(self):
        down = any(self.button in dev[2] for dev in self.devices.values())
        if down != self.pressed:
            self.pressed = down
            self.on_change(down)

    def _handle(self, path, report):
        dev = self.devices[path]
        parsed = dev[1](report)
        if not parsed:
            return
        down, lstick, rstick = parsed
        if self.on_pad:
            for name in PAD:
                if name in down and name not in dev[2]:
                    self.on_pad(name)
        dev[2] = down
        if (self._stick_from in (None, path) or max(map(abs, rstick + lstick)) > STICK_MOVED):
            self._stick_from, self.stick, self.lstick = path, rstick, lstick
        self._update_pressed()

    def run(self):
        last_scan = 0.0
        while True:
            if time.monotonic() - last_scan > self.RESCAN:
                self._scan()
                last_scan = time.monotonic()
            if not self.devices:
                time.sleep(1)
                continue
            by_fd = {dev[0]: path for path, dev in self.devices.items()}
            try:
                ready, _, _ = select.select(list(by_fd), [], [], 1)
            except (OSError, ValueError):
                ready = []
            for fd in ready:
                path = by_fd[fd]
                try:
                    while True:                # drain: keep up with ~250 reports a second
                        self._handle(path, os.read(fd, 64))
                except BlockingIOError:
                    pass
                except OSError:                # controller went away (sleep/resume, unplugged): rescan finds it
                    self._drop(path)


if __name__ == "__main__":                     # python3 deckbutton.py [BUTTON]: print what the app would see
    import sys
    print("controllers:", find_controllers() or "none")
    w = ButtonWatcher(sys.argv[1] if len(sys.argv) > 1 else "R4",
                      lambda down: print("talk button", "down" if down else "up", flush=True),
                      lambda name: print(name, flush=True))
    w.start()
    while True:
        time.sleep(0.5)
        if max(map(abs, w.stick)) > STICK_MOVED:
            print(f"right stick {w.stick[0]:+.2f} {w.stick[1]:+.2f}", flush=True)
