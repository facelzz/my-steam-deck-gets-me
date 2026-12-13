"""One-time steps at the first start of a new version.

An update is done by the version BEFORE it (git checkout, packages, the addon, restart), so whatever a new version
needs changed on the Deck can only happen when it starts for the first time. Every step is safe to repeat; a marker
in .cache keeps the whole to once per version. The sleeper calls run() before anything else.
Not here, because they must wait for the right moment: the addon in WoW (updater.sync_addons, while WoW has not
loaded it) and the old camera lock in Steam's layout (sleeper.drop_camera_lock, when Steam is closed).
"""

import time
from pathlib import Path

import talkbutton
import updater
from deckbutton import BUTTONS

ROOT = Path(__file__).resolve().parent.parent


def talk_button():
    """Versions up to 0.6.6 had no saved talk button. It was R4, unless the installer put its camera lock on another
    back button: then that one is the talk button. From here on it is chosen in the wheel."""
    saved = talkbutton.load().get("button")
    if saved in BUTTONS:
        return f"stays {saved}"
    import steam_modeshift as layout
    locked = set()
    for f in layout.layout_files():
        locked |= set(layout.camera_locks(f.read_text(encoding="utf-8")))
    if len(locked) == 1:
        button, why = locked.pop(), "the old camera lock is on it"
    else:
        button, why = talkbutton.DEFAULT, "the usual one"
    talkbutton.save(button)
    return f"{button} ({why})"


def menu_bar_icon():
    """New in 0.7.0: an icon in the desktop's menu bar (pause, restart, quit) and an entry in the app menu."""
    if not updater.is_installed_copy():
        return "skipped (the developer's folder)"
    import desktop
    return desktop.install()


STEPS = [("talk button", talk_button), ("menu-bar icon", menu_bar_icon)]


def run(log, steps=None):
    version = updater.local_release().get("version", "0")
    marker = ROOT / ".cache" / f"migrated-{version}"
    if marker.exists():
        return False
    for name, step in (STEPS if steps is None else steps):
        try:
            log(f"first start of {version}: {name}: {step()}")
        except Exception as e:                           # one step failing must not stop the others, or the app
            log(f"first start of {version}: {name}: FAILED ({e!r})")
    marker.parent.mkdir(exist_ok=True)
    marker.write_text(time.strftime("%Y-%m-%d %H:%M:%S\n"))
    return True
