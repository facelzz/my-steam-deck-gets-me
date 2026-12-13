#!/usr/bin/env python3
"""What the app puts into KDE's desktop: both in your own folders, no root password, removed by the uninstaller.

  ~/.config/systemd/user/<name>-icon.service    the menu-bar icon (service/trayicon.py), started with the desktop;
                                                Game Mode has no menu bar and it does not run there
  ~/.local/share/applications/<name>.desktop    "My Steam Deck Gets Me" in the app menu: starts the app and the
                                                icon again after a Quit
<name> = this folder's name, as for the app's own service.

  python3 desktop.py install | uninstall | status
"""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TITLE = "My Steam Deck Gets Me"


def paths(home=None, name=None):
    home, name = Path(home or Path.home()), name or ROOT.name
    return home / f".config/systemd/user/{name}-icon.service", home / f".local/share/applications/{name}.desktop"


def unit_text(root=ROOT):
    return f"""[Unit]
Description={TITLE}: the menu-bar icon (Desktop Mode only)
PartOf=plasma-workspace.target

[Service]
ExecStart="{root}/envs/sherpa/bin/python" -u "{root}/service/trayicon.py"
Restart=on-failure
RestartSec=10
StandardOutput=append:{root}/.cache/icon.log
StandardError=append:{root}/.cache/icon.log

[Install]
WantedBy=plasma-workspace.target
"""


def entry_text(root=ROOT, name=None):
    name = name or root.name
    return f"""[Desktop Entry]
Type=Application
Name={TITLE}
Comment=Talk to type in World of Warcraft. Starts the voice app and its menu-bar icon.
Exec=systemctl --user start {name} {name}-icon
Icon={root}/service/icons/app-128.png
Terminal=false
Categories=Utility;
"""


def systemctl(*args):
    return subprocess.run(["systemctl", "--user", *args], capture_output=True, text=True)


def _write(path, text):
    if path.exists() and path.read_text() == text:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text)
    tmp.replace(path)
    return True


def install(home=None, ctl=systemctl):
    """Write both files (again, if their text changed), switch the icon on, and start it if the desktop is up."""
    unit, entry = paths(home)
    changed = _write(unit, unit_text())
    _write(entry, entry_text())
    (ROOT / ".cache").mkdir(exist_ok=True)
    ctl("daemon-reload")
    ctl("enable", unit.name)
    if ctl("is-active", "plasma-workspace.target").stdout.strip() != "active":
        return "set up; it shows the next time the desktop starts"
    ctl("restart" if changed else "start", unit.name)
    return "in the menu bar"


def uninstall(home=None, ctl=systemctl):
    unit, entry = paths(home)
    ctl("disable", "--now", unit.name)
    gone = [p.name for p in (unit, entry) if p.exists()]
    for p in (unit, entry):
        p.unlink(missing_ok=True)
    ctl("daemon-reload")
    return "removed: " + ", ".join(gone) if gone else "nothing to remove"


def status(home=None, ctl=systemctl):
    unit, entry = paths(home)
    return (f"menu-bar icon: {'set up' if unit.exists() else 'not set up'}, "
            f"{ctl('is-active', unit.name).stdout.strip() or 'unknown'}; "
            f"app-menu entry: {'there' if entry.exists() else 'not there'}")


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "status"
    if what not in ("install", "uninstall", "status"):
        sys.exit(__doc__)
    print({"install": install, "uninstall": uninstall, "status": status}[what]())
