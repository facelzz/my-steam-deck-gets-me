"""Where World of Warcraft is on this machine: one finder for the app, the installer and the uninstaller.

  python3 service/wowfolders.py              the game folders found (_forever_, _retail_, ...), one per line
  python3 service/wowfolders.py set FOLDER   remember a folder the player showed (settings.json "wow_folder") and
                                             print the game folders in it; exit 1 and nothing saved if it holds none
  python3 service/wowfolders.py battlenet    the folders holding Battle.net's launcher

It looks, in this order, at: the folder the player showed; every Proton prefix of every Steam library (Battle.net
as a non-Steam game); Lutris, Bottles, Heroic, Faugus and plain Wine prefixes in their usual places. Inside a prefix
it takes the usual install folder AND what Battle.net itself wrote down (ProgramData/Battle.net/Agent/product.db
holds the install folder of each game), so a WoW installed on another drive or under another name is found too.

Standard library only, and nothing is kept between calls: the installer runs this before the app's own Python
exists, and it takes a few milliseconds."""
import json
import re
import sys
from pathlib import Path

SETTINGS = Path(__file__).resolve().parent / "settings.json"
USUAL = ("Program Files (x86)/World of Warcraft", "Program Files/World of Warcraft", "Games/World of Warcraft",
         "World of Warcraft")
LAUNCHERS = ("Battle.net Launcher.exe", "Battle.net.exe")


def _glob(base, pattern):
    try:
        return sorted(base.glob(pattern))
    except OSError:
        return []


def _read(path, limit=4_000_000):
    try:
        with open(path, "rb") as f:
            return f.read(limit)
    except OSError:
        return b""


def steam_roots():
    home = Path.home()
    roots = [home / ".local/share/Steam", home / ".steam/steam", home / ".steam/root",
             home / ".var/app/com.valvesoftware.Steam/.local/share/Steam",
             home / ".var/app/com.valvesoftware.Steam/data/Steam"]
    for r in list(roots):                                   # the other libraries (an SD card, a second drive)
        text = _read(r / "steamapps/libraryfolders.vdf").decode("utf-8", "replace")
        roots += [Path(p.replace("\\\\", "/")) for p in re.findall(r'"path"\s+"([^"]+)"', text)]
    out = {}
    for r in roots:                                         # (~/.steam/steam is a link to the first one)
        try:
            if r.is_dir():
                out.setdefault(r.resolve(), r)
        except OSError:
            pass
    return list(out.values())


def prefixes():
    """Every Wine prefix worth a look (a folder with drive_c in it), each once."""
    home = Path.home()
    found = []
    for r in steam_roots():
        found += _glob(r, "steamapps/compatdata/*/pfx")
    for cfg in (home / ".config/lutris/games", home / ".local/share/lutris/games",
                home / ".var/app/net.lutris.Lutris/config/lutris/games",
                home / ".var/app/net.lutris.Lutris/data/lutris/games"):
        for yml in _glob(cfg, "*.yml"):                     # Lutris writes each game's prefix and exe there
            text = _read(yml, 200_000).decode("utf-8", "replace")
            for m in re.finditer(r"^\s*(?:prefix|exe):\s*['\"]?(/[^'\"\n]+)", text, re.M):
                p = Path(m.group(1).strip())
                found += [q for q in (p, *p.parents) if (q / "drive_c").is_dir()][:1]
    for base, pattern in ((home, "Games/*"), (home, "Games/*/*"), (home, "Games/Heroic/Prefixes/*/*"),
                          (home, ".var/app/com.usebottles.bottles/data/bottles/bottles/*"),
                          (home, ".local/share/bottles/bottles/*"), (home, "Faugus/*"), (home, ".wine"),
                          (Path("/run/media"), "*/Games/*"), (Path("/run/media"), "*/*/Games/*")):
        found += _glob(base, pattern)
    out, seen = [], set()
    for p in found:
        try:
            if not (p / "drive_c").is_dir():
                continue
            key = p.resolve()
        except OSError:
            continue
        if key not in seen:
            seen.add(key)
            out.append(p)
    return out


def _child(folder, name):
    """folder/name as Windows sees it: the case of the letters does not matter there."""
    direct = folder / name
    if direct.exists():
        return direct
    try:
        return next((c for c in folder.iterdir() if c.name.lower() == name.lower()), None)
    except OSError:
        return None


def to_linux(prefix, windows_path):
    """'D:/Games/World of Warcraft' as a folder of this machine, or None. The prefix's dosdevices says where each
    drive letter leads (c: is drive_c, z: is the whole machine, others are what the player set up)."""
    m = re.match(r"^([A-Za-z]):[/\\]*(.*)$", windows_path)
    if not m:
        return None
    letter, rest = m.group(1).lower(), [p for p in re.split(r"[/\\]+", m.group(2)) if p]
    drive = prefix / "dosdevices" / f"{letter}:"
    try:
        drive = drive.resolve() if drive.exists() else {"c": prefix / "drive_c", "z": Path("/")}.get(letter)
    except OSError:
        return None
    if drive is None or not drive.is_dir():
        return None
    folder = drive
    for part in rest:
        folder = _child(folder, part)
        if folder is None:
            return None
    return folder


def battlenet_says(prefix):
    """The folders Battle.net wrote into its product.db in this prefix (its own, and each game's). The file is
    Battle.net's own binary format: every text in it has its length in the byte before it."""
    data = _read(prefix / "drive_c/ProgramData/Battle.net/Agent/product.db")
    out = []
    for m in re.finditer(rb"[A-Za-z]:/", data):
        i = m.start()
        texts = []
        if i >= 1:
            n = data[i - 1]
            if i >= 2 and data[i - 2] & 0x80:               # a length over 127 takes two bytes
                n = (data[i - 2] & 0x7F) | (n << 7)
            texts.append(data[i:i + n])
        texts.append(re.match(rb"[^\x00-\x1f]{3,300}", data[i:]).group(0))      # in case the length was not one
        for raw in texts:
            folder = to_linux(prefix, raw.decode("utf-8", "replace"))
            if folder is not None and folder.is_dir() and folder not in out:
                out.append(folder)
    return out


def is_game_folder(folder):
    """_forever_, _retail_, _classic_ ...: named like that and holding the game."""
    try:
        return (re.fullmatch(r"_\w+_", folder.name) is not None and folder.is_dir()
                and any((folder / n).exists() for n in ("Wow.exe", "Interface", "WTF", "Data")))
    except OSError:
        return False


def game_folders_in(folder):
    try:
        return sorted(g for g in folder.iterdir() if g.name.startswith("_") and is_game_folder(g))
    except OSError:                                         # no such folder: the usual answer
        return []


def near(folder):
    """The game folders in or around a folder a person picked: the World of Warcraft folder itself, a game folder,
    something inside one, or the folder one or two steps above it."""
    folder = Path(folder).expanduser()
    for f in (folder, *list(folder.parents)[:3]):
        if is_game_folder(f):
            return [f]
    for f in (folder, *_glob(folder, "World of Warcraft"), *_glob(folder, "*/World of Warcraft")):
        if game_folders_in(f):
            return game_folders_in(f)
    return []


def saved_folder():
    try:
        saved = json.loads(SETTINGS.read_text()).get("wow_folder")
    except (OSError, ValueError, AttributeError):
        return None
    return Path(saved) if isinstance(saved, str) and saved else None


def game_folders():
    """Every WoW game folder found (_forever_, _retail_, ...), each once, sorted."""
    found = near(saved_folder()) if saved_folder() else []
    for prefix in prefixes():
        tried = [prefix / "drive_c" / u for u in USUAL] + battlenet_says(prefix)
        for wow in tried:
            found += game_folders_in(wow)
    out = {}
    for g in found:
        try:
            out.setdefault(g.resolve(), g)
        except OSError:
            pass
    return sorted(out.values())


def forever():
    """The WoW Forever folder the app reads the addon's saved files from: of several, the one played last (the
    newest saved file). None when there is none."""
    def played(g):
        times = []
        for f in _glob(g, "WTF/Account/*/SavedVariables/*.lua"):
            try:
                times.append(f.stat().st_mtime)
            except OSError:
                pass
        return max(times, default=0)
    found = [g for g in game_folders() if g.name == "_forever_"]
    return max(found, key=played) if found else None


def battlenet_folders():
    """The folders holding Battle.net's launcher: the usual place in each prefix, and where Battle.net says it is."""
    out = []
    for prefix in prefixes():
        for folder in [prefix / "drive_c/Program Files (x86)/Battle.net"] + battlenet_says(prefix):
            if any((folder / n).exists() for n in LAUNCHERS) and folder not in out:
                out.append(folder)
    return out


def remember(folder):
    """Save the folder a person showed. Returns the game folders in it; nothing is saved when there are none."""
    found = near(folder)
    if found:
        try:
            saved = json.loads(SETTINGS.read_text())
        except (OSError, ValueError):
            saved = {}
        saved = saved if isinstance(saved, dict) else {}
        SETTINGS.write_text(json.dumps({**saved, "wow_folder": str(found[0].parent)}, indent=1))
    return found


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else ""
    if what == "set" and len(sys.argv) > 2:
        folders = remember(sys.argv[2])
    elif what == "battlenet":
        folders = battlenet_folders()
    elif not what:
        folders = game_folders()
    else:
        sys.exit(__doc__)
    print("\n".join(map(str, folders)), end="\n" if folders else "")
    sys.exit(0 if folders or what == "battlenet" else 1)
