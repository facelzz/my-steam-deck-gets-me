#!/usr/bin/env python3
"""The talk button in Steam's controller layout for the Battle.net shortcut (used by install.sh and by the app).

The app reads the talk button (R4 unless chosen otherwise) from the controller itself. So in Steam's layout that button
must do NOTHING: whatever it does there (a mouse click, a key) would happen too, each time you talk.

Up to v0.6.8 the installer also put a "camera lock" on it: a mode shift that turned the right joystick into a D-pad
without commands while the button was held, so that aiming on the wheel did not turn the camera. The wheel now stays
open with no button held and the addon keeps the camera still, so the lock has no use any more. `setup` and `remove`
take it off, and the app runs `remove` by itself for installs that still have it (sleeper.py: the next time Steam is
closed). Only that kind of mode shift is touched: the right joystick, on a back button, to a D-pad WITHOUT commands.

  python3 steam_modeshift.py check [BUTTON]    exit 0 = nothing to do, 1 = `setup` would change something, 2 = no layout
  python3 steam_modeshift.py setup [BUTTON]    BUTTON does nothing in Steam any more; the old camera lock goes; the talk
                                               button until now gets back what it did before (backups/.../buttons.json,
                                               else from the saved original)
  python3 steam_modeshift.py remove [BUTTON]   only take the old camera lock off BUTTON (the button stays empty)
  python3 steam_modeshift.py restore           put the saved original back: the layout before the first `setup`
BUTTON: L4, R4, L5 or R5 (R4 if left out). Everything else in the layout stays as it is.

Steam's layout files are plain text (an undocumented format), synced through Steam Cloud. Steam must be CLOSED while
the file is written, or it overwrites it; on its next start it keeps and uploads ours (tested on a Steam Deck OLED,
November 2026). The original is saved before the first change, and a dated copy before `remove`.
(The file's name is from the time when it added the mode shift; install.sh and the public file list use it.)
"""

import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

STEAM = Path.home() / ".local/share/Steam"
BACKUP_DIR = Path(__file__).resolve().parent.parent / "backups"
# our name -> Steam's name
BACK_BUTTONS = {"L4": "button_back_left_upper", "R4": "button_back_right_upper",
                "L5": "button_back_left", "R5": "button_back_right"}


def steam_running():
    return subprocess.run(["pgrep", "-x", "steam"], capture_output=True).returncode == 0


def _folder_name(text):
    """Steam's folder name for a non-Steam game: lowercase, only letters, digits and spaces."""
    return re.sub(r"[^a-z0-9 ]", "", text.lower())


def layout_files():
    """The layouts of the Battle.net shortcut. Steam names a non-Steam game's layout folder after its exe ("Battle.net
    Launcher.exe" -> "battlenet launcherexe") or after the shortcut's name ("Battle.net" -> "battlenet"; seen with the
    Steam Controller, 2026). In it the Deck's own controls have controller_neptune.vdf; another controller has a file
    named after it (the Steam Controller: its serial number). The back buttons have the same names in all of them."""
    names = set()
    for vdf in STEAM.glob("userdata/*/config/shortcuts.vdf"):
        data = vdf.read_bytes()
        for m in re.finditer(rb"/[^\"\x00/]*?(Battle\.net Launcher\.exe)", data):
            names.add(_folder_name(m.group(1).decode()))
        for m in re.finditer(rb"(?i)\x01appname\x00([^\x00]*)\x00\x01exe\x00[^\x00]*Battle\.net Launcher\.exe", data):
            names.add(_folder_name(m.group(1).decode(errors="replace")))
    files = []
    for name in sorted(n for n in names if n.strip()):
        for f in sorted(STEAM.glob(f"steamapps/common/Steam Controller Configs/*/config/{name}/*.vdf")):
            try:
                if '"controller_mappings"' in f.read_text(encoding="utf-8", errors="replace")[:200]:
                    files.append(f)
            except OSError:
                pass
    return files


def _input_block(text, start, key):
    """(start, end) of `"key" { ... }` at three tabs, searched from `start` until the group ends."""
    group_end = text.index("\n\t}\n", start)
    i = text.find(f'\t\t\t"{key}"\n', start, group_end)
    if i < 0:
        return None
    return i, text.index("\n\t\t\t}\n", i) + len("\n\t\t\t}\n")


def _switches_group(text):
    """Start of the button group the preset marks as "switch active"."""
    m = re.search(r'"(\d+)"\t\t"switch active"', text)
    if not m:
        return None
    g = re.search(r'\t"group"\n\t\{\n\t\t"id"\t\t"' + m.group(1) + r'"\n\t\t"mode"\t\t"switches"', text)
    return g.start() if g else None


def _group(text, n):
    """(start, end) of the group with id n."""
    m = re.search(r'\t"group"\n\t\{\n\t\t"id"\t\t"' + str(n) + r'"\n', text)
    return (m.start(), text.index("\n\t}\n", m.start()) + len("\n\t}\n")) if m else None


def _button_block(text, button):
    """What a back button does: its block in the layout ("" = nothing)."""
    sw = _switches_group(text)
    b = _input_block(text, sw, BACK_BUTTONS[button]) if sw is not None else None
    return text[b[0]:b[1]] if b else ""


def _set_block(text, button, block):
    """The layout in which `button` does what `block` says ("" = nothing)."""
    sw = _switches_group(text)
    b = _input_block(text, sw, BACK_BUTTONS[button])
    if b:
        text = text[:b[0]] + text[b[1]:]
    if block:
        inputs = text.index('\t\t"inputs"\n\t\t{\n', sw) + len('\t\t"inputs"\n\t\t{\n')
        text = text[:inputs] + block + text[inputs:]
    return text


def camera_locks(text):
    """{button: group id} for each back button with the camera lock of older versions (added by the installer, or by
    hand as it described): a mode shift of the right joystick to a D-pad without commands."""
    found = {}
    if _switches_group(text) is None:
        return found
    for name in BACK_BUTTONS:
        m = re.search(r'"mode_shift right_joystick (\d+)"', _button_block(text, name))
        g = m and _group(text, m.group(1))
        if g and '\t\t"mode"\t\t"dpad"\n' in text[g[0]:g[1]] and '"binding"' not in text[g[0]:g[1]]:
            found[name] = m.group(1)
    return found


def what_buttons_do(text):
    """{button: what it also does in Steam's layout}, in words that finish "In Steam, L5 also ...". A back button
    that does nothing is left out. Read only: the app warns the player and changes nothing (user, 2026-12-11).
    Our own old camera lock is left out too: the app takes that off by itself, there is nothing for the player to do."""
    out, locks = {}, camera_locks(text)
    for name in BACK_BUTTONS:
        words = []
        for action in re.findall(r'"binding"\s+"([^"]*)"', _button_block(text, name)):
            kind, _, rest = action.strip().partition(" ")
            arg = rest.split(",")[0].strip()
            plain = re.fullmatch(r"[A-Za-z0-9_]{1,16}", arg) is not None
            if kind == "mode_shift":
                if name in locks:
                    continue
                w = "changes what another control does"
            elif kind == "mouse_button":
                w = {"LEFT": "does a left click", "RIGHT": "does a right click",
                     "MIDDLE": "does a middle click"}.get(arg, "presses a mouse button")
            elif kind == "mouse_wheel":
                w = "scrolls"
            elif kind == "key_press":
                w = f"presses the {arg} key" if plain else "presses a key"
            elif kind == "xinput_button":
                w = f"presses the controller's {arg} button" if plain else "presses a controller button"
            elif kind in ("", "empty_binding"):
                continue
            else:
                w = "does a Steam action"
            if w not in words:
                words.append(w)
        if words:
            out[name] = " and ".join(words[:2])
    return out


def busy_buttons():
    """what_buttons_do() for the layout of the WoW shortcut; {} when there is none."""
    out = {}
    for f in layout_files():
        out.update(what_buttons_do(f.read_text(encoding="utf-8")))
    return out


def remove_camera_lock(text, buttons=None, give_back=None):
    """(the layout without the camera lock, the buttons it was on); only on `buttons` if given. A button that had it
    does nothing afterwards, or what give_back = {button: block} says. Its D-pad group and the preset's line go too."""
    locks = {b: n for b, n in camera_locks(text).items() if buttons is None or b in buttons}
    for name in locks:
        text = _set_block(text, name, (give_back or {}).get(name, ""))
    for n in set(locks.values()):
        if f'"mode_shift right_joystick {n}"' in text:       # another button still shifts to that group
            continue
        text = re.sub(rf'\t\t\t"{n}"\t\t"right_joystick (?:active|inactive) modeshift"\n', "", text)
        g = _group(text, n)
        text = text[:g[0]] + text[g[1]:]
    if text.count("{") != text.count("}"):
        raise ValueError("internal error: braces don't match")
    return text, sorted(locks)


def free_button(text, button, before, previous=None):
    """The layout in which the talk button does nothing in Steam. before = {button: its block before it was the talk
    button}; previous = the talk button until now, if known."""
    if _switches_group(text) is None:
        raise ValueError("this layout has no button group to change")
    # 1. the old camera lock goes; a button that had it gets back what it did, unless it is the talk button now
    text, had = remove_camera_lock(text, give_back={n: b for n, b in before.items() if n != button})
    # 2. the talk button until now gets back what it did (if nothing was put on it since)
    if previous and previous != button and previous not in had and '"binding"' not in _button_block(text, previous):
        text = _set_block(text, previous, before.get(previous, ""))
    # 3. the talk button does nothing
    text = _set_block(text, button, "")
    if text.count("{") != text.count("}"):
        raise ValueError("internal error: braces don't match")
    return text


def backup_path(f):
    return BACKUP_DIR / f.parent.name / f.name


def _kept(f):
    """(what we kept about the back buttons, its file): {button: its block before it was the talk button, "talk": the
    talk button as last set up}."""
    kept_file = backup_path(f).with_name("buttons.json")
    try:
        kept = json.loads(kept_file.read_text())
    except (OSError, ValueError):
        kept = {}
    return (kept if isinstance(kept, dict) else {}), kept_file


def _write(f, text):
    """Write a layout in one step: never half a file, whatever happens meanwhile (a shutdown, for example)."""
    new = f.with_name(f.name + ".new")
    new.write_text(text, encoding="utf-8")
    os.replace(new, f)


def remember_buttons(f, text, button):
    """Keep what `button` does now, as it becomes the talk button. Returns ({button: block} for all we know: what was
    kept at earlier switches, else the saved original, without mode shifts as their group may not exist any more;
    the talk button until now or None)."""
    original = backup_path(f).read_text(encoding="utf-8")
    before = {n: b for n in BACK_BUTTONS if "mode_shift" not in (b := _button_block(original, n))}
    kept, kept_file = _kept(f)
    previous = kept.get("talk") if kept.get("talk") in BACK_BUTTONS else next(iter(camera_locks(text)), None)
    now = _button_block(text, button)
    if "mode_shift right_joystick" not in now and (previous != button or '"binding"' in now):
        kept[button] = now                               # ("" = it did nothing; a talk button set by hand since: kept)
    kept["talk"] = button
    kept_file.write_text(json.dumps(kept, indent=1))
    return {**before, **{n: b for n, b in kept.items() if n in BACK_BUTTONS}}, previous


def needs_setup(f, text, button):
    """Would `setup` change this layout? The button does something, an old camera lock is left, or another button
    was the talk button until now (it gets back what it did)."""
    return ('"binding"' in _button_block(text, button) or bool(camera_locks(text))
            or _kept(f)[0].get("talk") not in (None, button))


def remove_from_file(f, button=None):
    """Take the old camera lock off `button` (None: off every back button that has it) in one layout file (Steam
    must be closed). Returns the dated copy of the layout as it was, or None if there was no lock to remove."""
    text = f.read_text(encoding="utf-8")
    new, had = remove_camera_lock(text, buttons=[button] if button else None)
    if not had:
        return None
    copy = backup_path(f).with_name(time.strftime("before-removing-the-camera-lock-%Y%m%d-%H%M%S.vdf"))
    copy.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(f, copy)
    _write(f, new)
    kept, kept_file = _kept(f)
    kept_file.write_text(json.dumps({**kept, "talk": button or had[0]}, indent=1))
    return copy


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "check"
    button = sys.argv[2] if len(sys.argv) > 2 else "R4"
    if cmd not in ("check", "setup", "remove", "restore") or button not in BACK_BUTTONS:
        sys.exit(__doc__)
    files = layout_files()
    if not files:
        print("No Steam controller layout for the Battle.net shortcut yet. Open it once in Steam (Controller settings"
              " > Edit layout), change anything and back, then run this again. Or set it up by hand.")
        sys.exit(2)
    if cmd == "check":
        texts = [(f, f.read_text(encoding="utf-8")) for f in files]
        todo = any(needs_setup(f, t, button) for f, t in texts)
        locks = sorted({b for _, t in texts for b in camera_locks(t)})
        does = any('"binding"' in _button_block(t, button) for _, t in texts) and button not in locks
        print(f"{button} in Steam's layout: " + ("does something else too" if does else "does nothing else")
              + (f"; old camera lock on {', '.join(locks)}" if locks else "")
              + ("" if todo else ": nothing to do"))
        sys.exit(1 if todo else 0)
    if steam_running():
        print("Steam is running. Close it first (Desktop Mode: Steam menu > Exit), then try again.")
        sys.exit(3)
    failed = False
    for f in files:
        if cmd == "setup":
            text = f.read_text(encoding="utf-8")
            if not needs_setup(f, text, button):
                print(f"nothing to do: {f}")
                continue
            b = backup_path(f)
            b.parent.mkdir(parents=True, exist_ok=True)
            if not b.exists():                           # keep the very first original
                shutil.copy2(f, b)
            before, previous = remember_buttons(f, text, button)
            _write(f, free_button(text, button, before, previous))
            print(f"done: {button} does nothing else in {f}\n  original saved in {b}")
        elif cmd == "remove":
            copy = remove_from_file(f, button)
            print(f"done: the old camera lock is off {button} in {f}\n  the layout as it was: {copy}" if copy
                  else f"no old camera lock on {button}: {f}")
        else:                                            # restore
            b = backup_path(f)
            if not b.exists():
                print(f"no saved original for {f}")
                failed = True
                continue
            shutil.copy2(b, f)
            kept, kept_file = _kept(f)
            if "talk" in kept:                           # (the original knows no talk button of ours)
                kept.pop("talk")
                kept_file.write_text(json.dumps(kept, indent=1))
            print(f"restored: {f}")
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
