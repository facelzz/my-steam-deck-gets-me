#!/usr/bin/env python3
"""The talk button: which back button of the Deck or the Steam Controller the player holds to talk (L4, R4, L5 or R5; R4 unless chosen).

It is chosen in the game: the wheel's Options > Talk button (the app sees the pick, it drives the wheel). It is saved
in service/settings.json ("button"), where the app reads it at its start.
The addon shows the button in its hints, but WoW doesn't let addons read files. So the app writes it into the addon's
Setup.lua, which WoW loads with the addon; again at each start, because an addon update brings its own Setup.lua.
Setup.lua also says what the four back buttons do in Steam's controller layout, so the addon can warn when one of
those becomes the talk button. The app only reads that layout for this: it changes nothing in Steam.

  python3 talkbutton.py get        the saved button
  python3 talkbutton.py set L4     save it and tell the addon (the app follows at its next start)
  python3 talkbutton.py steam L4   one line if L4 also does something in Steam's layout (nothing if not)
"""

import json
import re
import sys
from pathlib import Path

from deckbutton import BUTTONS

SETTINGS = Path(__file__).resolve().parent / "settings.json"
DEFAULT = "R4"


def load():
    try:
        saved = json.loads(SETTINGS.read_text())
    except (OSError, ValueError):
        saved = {}
    return saved if isinstance(saved, dict) else {}


def saved_button():
    button = load().get("button")
    return button if button in BUTTONS else DEFAULT


def save(button):
    SETTINGS.write_text(json.dumps({**load(), "button": button}, indent=1))


def setup_text(button, steam=None):
    """Setup.lua. steam = {button: words that finish "In Steam, L5 also ..."}; anything odd in them is left out."""
    items = ", ".join(f'{b} = "{w}"' for b, w in sorted((steam or {}).items())
                      if b in BUTTONS and re.fullmatch(r"[A-Za-z0-9 '()_-]{1,80}", w))
    return ("-- written by the app: the talk button (change it in the wheel: Options > Talk button), and what the back\n"
            "-- buttons also do in Steam's controller layout (the addon warns when one of those becomes the talk button)\n"
            f'WowVoiceSetup = {{ button = "{button}", steam = {{ {items} }} }}\n')


def tell_addon(button, dirs=None, log=lambda msg: None, steam=None):
    """Write the button into every installed addon that has a Setup.lua (older versions don't). Never raises: wrong
    hints are no reason for the app not to start."""
    if dirs is None:
        import updater
        dirs = updater.addon_dirs()
    if steam is None:
        try:
            import steam_modeshift
            steam = steam_modeshift.busy_buttons()
        except Exception as e:                        # an unknown layout format must not stop the app
            log(f"talk button: Steam's layout could not be read ({e})")
            steam = {}
    text = setup_text(button, steam)
    for d in dirs:
        f = d / "Setup.lua"
        try:
            if f.is_file() and f.read_text(errors="replace") != text:
                f.write_text(text)
                log(f"talk button: the addon in {d.parents[2].name} now shows {button}")
        except OSError as e:
            log(f"talk button: can't write {f}: {e}")


def main():
    args = sys.argv[1:]
    if args == ["get"]:
        print(saved_button())
    elif len(args) == 2 and args[0] == "set" and args[1] in BUTTONS:
        save(args[1])
        tell_addon(args[1])
    elif args[:1] == ["steam"] and len(args) <= 2:       # one line if the button also does something in Steam
        import steam_modeshift
        button = args[1] if len(args) == 2 else saved_button()
        also = steam_modeshift.busy_buttons().get(button)
        if also:
            print(f"In Steam's controller layout, {button} also {also}.")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
