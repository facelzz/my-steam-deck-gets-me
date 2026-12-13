"""The channel ring: the tool decides WHICH slot (it reads the right stick from the controller), the
WowVoice addon decides WHAT a slot is (channels, names, commands: only WoW knows those) and draws it.

8 slots clockwise from the top (design: design/handoff, concept B). Push the stick towards a slot (highlight),
let it go back to the middle = pick. In every sub-ring the NW slot (8, the grey stone sector) is "Back".
The menus (MENUS): the top wheel has Say, Party, Guild, Players, Yell, Commands, World, Options. Players holds
Whisper, Friends and Recent; Commands holds Emotes; Options holds When to send and Talk button.
A pick of a slot that is always empty (EMPTY) does nothing: the wheel stays open. In the lists that WoW fills
(whispers, friends, recent people, world chats) the app can't see which slots are empty: there such a pick changes
nothing in the game and closes the wheel.
The wheel opens on a double press of the talk button.
  tap-tap   (2nd press short): it stays open with no button held. It closes after a pick that is not a sub-ring,
            when nothing was aimed at for IDLE seconds, or from outside (close(): any press of the talk button, or
            B). Nothing is picked then.
  tap-hold  (2nd press held RELEASE_PICKS or longer): letting go picks what the stick points at (release());
            nothing aimed at = it closes. A sub-ring picked this way stays open like tap-tap.
Signals to the addon (keys that type nothing):
  Shift+F1..F8     highlight slot 1..8
  Ctrl+Shift+F1    ring open          Ctrl+Shift+F2  ring close         Ctrl+Shift+F3  pick the highlighted slot
The camera stays still through the addon (two frames of its own hear the sticks while the wheel is open and keep the
right one from the camera), so nothing here holds sticks or plays movement keys, and Steam's mode shift on the
talk button is no longer needed.
"""

import math
import threading
import time

# Must match the addon (topEntries / subEntries). Slots count from 0 here, from 1 in the addon.
# TOP = the top wheel, for the log. MENUS = the slots that open another menu; every other slot closes the wheel
# (a channel, a name, a command, a choice); what is in them only WoW knows.
TOP = ["Say", "Party", "Guild", "Players", "Yell", "Commands", "World", "Options"]    # Party = Raid/BG when in one
MENUS = {"top": {3: "Players", 5: "Commands", 6: "World", 7: "Options"},
         "Players": {0: "Whisper", 1: "Friends", 2: "Recent"},
         "Commands": {6: "Emotes"},                                # W, next to Back
         "Options": {0: "When to send", 1: "Talk button"}}
SEND_MENU = "When to send"                                        # its slots 1-5 = OPTIONS
EMPTY = {"Players": {3, 4, 5, 6}, "Options": {3, 4, 5, 6},        # the slots that never hold anything: a pick there
         "When to send": {5, 6}, "Talk button": {0, 1, 4}}        # does nothing (only the menus the app knows whole)
# The same for an addon before X-Compat 2 (v0.6.6 and older): no Players, Yell, Emotes or Talk button; the ways to
# send are Options' own slots 1-5, Commands is in Options.
TOP_1 = ["Say", "Party", "Guild", "Whisper", "Friends", "Recent", "World", "Options"]
MENUS_1 = {"top": {3: "Whisper", 4: "Friends", 5: "Recent", 6: "World", 7: "Options"}, "Options": {6: "Commands"}}
SEND_MENU_1 = "Options"
EMPTY_1 = {}                                                      # (there an empty pick closes the wheel, as it did)
SUB_SLOTS = 8
BACK = 7                                                          # NW slot in every sub-ring
OPTIONS = ["2 s", "3 s", "5 s", "Wait for me", "Send immediately"]           # the ways to send, slots 1-5 (static)
BUTTON_SLOTS = {2: "R4", 3: "R5", 5: "L5", 6: "L4"}               # Talk button: left buttons on the left (= the addon)
HYSTERESIS = 4.0                                                  # degrees: no flicker at sector borders
OPTION_VALUES = {"2 s": ("countdown", 2.0), "3 s": ("countdown", 3.0), "5 s": ("countdown", 5.0),
                 "Wait for me": ("wait", None), "Send immediately": ("immediate", None)}
PUSH, CENTER = 0.55, 0.25          # stick length to highlight / to count as back in the middle
IDLE = 5.0                         # seconds with the stick in the middle and nothing highlighted: the wheel closes
IDLE_HELD = 12.0                   # the same while the button that opened it is still held (the addon gives up at 15)
RELEASE_PICKS = 0.3                # the opening press held this long: letting go picks (shorter = tap-tap)
SIG_OPEN, SIG_CLOSE, SIG_PICK = 1, 2, 3


def slot_of(x, y, n, current=None):
    """n slots clockwise from the top; None while the stick isn't pushed far enough. Keeps `current` until the
    stick is HYSTERESIS degrees past the sector border."""
    if math.hypot(x, y) < PUSH:
        return None
    angle = math.degrees(math.atan2(x, y)) % 360
    width = 360 / n
    if current is not None:
        off = (angle - current * width + 180) % 360 - 180
        if abs(off) <= width / 2 + HYSTERESIS:
            return current
    return int((angle + width / 2) // width) % n


class RingSession:
    def __init__(self, watcher, keyboard, on_option, log, on_close=None, active=None, held=False, layout=1,
                 on_button=None):
        """on_close(why) is called once, whoever closes it. active() = WoW is still in front (our keys go to the
        window in front): asked twice a second. held = the press that opened it is still down (release() follows)."""
        self.held = held
        self.layout, self.on_button = layout, on_button   # layout = the addon's X-Compat: which menus it has
        self.top, self.menus, self.send_menu, self.empty = ((TOP, MENUS, SEND_MENU, EMPTY) if layout >= 2
                                                            else (TOP_1, MENUS_1, SEND_MENU_1, EMPTY_1))
        self.parent = {sub: menu for menu, subs in self.menus.items() for sub in subs.values()}
        self.settle = False               # a sub-ring opened by letting go: the stick goes back to the middle first
        self.watcher, self.keyboard, self.on_option, self.log = watcher, keyboard, on_option, log
        self.on_close, self.active = on_close, active or (lambda: True)
        self.level, self.slots = "top", len(self.top)
        self.highlight = None
        self.closed = False
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True)

    def start(self):
        self.keyboard.signal(SIG_OPEN)
        self.thread.start()

    def _run(self):
        used = asked = time.monotonic()                       # the stick was last out of the middle / active() asked
        while not self.stop.is_set():
            x, y = self.watcher.stick
            s = slot_of(x, y, self.slots, self.highlight)
            with self.lock:
                if self.closed:
                    return
                now = time.monotonic()
                if now - asked >= 0.5:
                    asked = now
                    if not self.active():                     # another window: no key of ours may go there
                        self._close("WoW is not in front", tell=False)
                        return
                if self.settle and math.hypot(x, y) < CENTER:
                    self.settle = False
                if self.settle:                               # still pointing where the sub-ring was picked:
                    used = now                                # that is not an aim at one of its slots
                elif s is not None:
                    if s != self.highlight:
                        self.keyboard.highlight(s + 1)        # the addon draws it
                    self.highlight = s
                    used = now
                elif math.hypot(x, y) >= CENTER:              # between the middle and a slot: still aiming
                    used = now
                elif self.highlight is not None:
                    self._commit()
                    used = now
                elif now - used > (IDLE_HELD if self.held else IDLE):
                    self._close(f"nothing picked for {IDLE_HELD if self.held else IDLE:g} s")
                    return
            time.sleep(0.02)

    def _commit(self):
        k, self.highlight = self.highlight, None
        self.keyboard.signal(SIG_PICK)                    # the addon picks its highlighted slot
        self.log(f"ring: {self.top[k]}" if self.level == "top" else f"ring {self.level}: slot {k + 1}")
        if k in self.empty.get(self.level, ()):           # nothing there: nothing happens (the addon only
            return                                        # takes its highlight off), the wheel stays
        if self.level != "top" and k == BACK:             # back up one level
            self.level = self.parent[self.level]
        elif k in self.menus.get(self.level, {}):         # another menu opens: the wheel stays
            self.level = self.menus[self.level][k]
        else:
            if self.level == self.send_menu and k < len(OPTIONS):
                self.on_option(OPTIONS[k], *OPTION_VALUES[OPTIONS[k]])
            elif self.level == "Talk button" and k in BUTTON_SLOTS and self.on_button:
                self.on_button(BUTTON_SLOTS[k])           # the addon changed its hints on the same pick
            self._close()                                 # a channel, name, command, emote, option or button
            return
        self.slots = len(self.top) if self.level == "top" else SUB_SLOTS

    def _close(self, why="a pick", tell=True):
        if not self.closed:
            self.closed = True
            if tell:
                self.keyboard.signal(SIG_CLOSE)
            self.log(f"wheel: closed ({why})")
            if self.on_close:
                self.on_close(why)

    def release(self, held):
        """The press that opened the wheel was let go after `held` seconds. Short (tap-tap): nothing changes, the
        wheel stays open and the stick picks. Held (tap-hold): what the stick points at is picked now; nothing
        aimed at = the wheel closes."""
        with self.lock:
            self.held = False
            if self.closed or held < RELEASE_PICKS:
                return
            if self.highlight is not None:
                self.settle = True                            # (only matters if a sub-ring opens)
                self._commit()
            else:
                self._close("let go, nothing aimed at")
            if self.closed:
                self.stop.set()

    def close(self, why):
        """Close it from outside (a press of the talk button, B). Nothing is picked."""
        self.stop.set()
        with self.lock:
            self._close(why)
