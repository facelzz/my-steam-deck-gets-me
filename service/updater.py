"""Updates from GitHub releases, installed by the app itself while WoW is closed (no button, nothing to press).

  When the app wakes (Battle.net starts) and when Wow.exe starts (before WoW loads its addons): ask GitHub for the
  newest release; if it is newer: git checkout of the release tag, packages, then the addon files. Then the app
  restarts itself. In the game the addon writes "updated to vX" (and "restart WoW / Steam" when the release needs it).
  The addon in WoW is replaced whenever it is OLDER than the app's own copy, whoever put it there (sync_addons): a
  copy from CurseForge too (user, 2026-12-11). CurseForge's app does not look into addon folders; it keeps its own
  version number until the person presses Update there, which unzips the same release over ours.
  (v0.5.0-0.5.11 had an in-game "Update now" button: WoW blocked its popups and reload. Removed.)
Only works in an installed copy (a git clone of the public repo); the developer's own copy never updates itself.

release.json (repo root): {"version": "0.5.0", "compat": 1, "after": "reload|restart_wow|restart_steam", "notes": "…"}
compat goes up only when the app and the addon stop understanding each other (a breaking change).
"""

import json
import re
import shutil
import subprocess
import time
import urllib.request
from pathlib import Path

REPO = "yerenutku/my-steam-deck-gets-me"
ROOT = Path(__file__).resolve().parent.parent
MARKER = ".installed-by-app"                 # in the addon folder: the installer put it there (the uninstaller only
                                             # removes such a copy; a copy from CurseForge is CurseForge's to remove)
FRESH = 60                                   # seconds after Wow.exe starts in which its addons are not loaded yet
ADDON, OLD_ADDON = "MySteamDeckGetsMe", "WowVoice"   # the addon folder; its name until v0.5.15
KEEP = []                                    # files the player edits: kept as they are across updates


def git(*args, check=True):
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True, check=check).stdout.strip()


def is_installed_copy():
    try:
        return REPO in git("remote", "get-url", "origin")
    except (subprocess.CalledProcessError, FileNotFoundError):
        return False


def local_release():
    try:
        return json.loads((ROOT / "release.json").read_text())
    except (OSError, ValueError):
        return {"version": "0", "compat": 1}


def vtuple(v):
    return tuple(int(x) for x in re.findall(r"\d+", str(v))[:3]) or (0,)


def latest_release():
    """The newest GitHub release's release.json, or None (offline, no release, ...)."""
    try:
        with urllib.request.urlopen(f"https://api.github.com/repos/{REPO}/releases/latest", timeout=8) as r:
            tag = json.load(r)["tag_name"]
        with urllib.request.urlopen(f"https://raw.githubusercontent.com/{REPO}/{tag}/release.json", timeout=8) as r:
            info = json.load(r)
        info["tag"] = tag
        return info
    except Exception:
        return None


def wow_roots():
    """WoW's game folders (_forever_, _retail_, ...) that can hold addons, wherever WoW is (wowfolders.py)."""
    import wowfolders
    return [r for r in wowfolders.game_folders() if (r / "Interface/AddOns").is_dir()]


def addon_enabled(roots=None):
    """Is the addon switched on in WoW? False only when WoW's newest AddOns.txt names it and says "disabled". WoW
    writes that file per character when the world is entered, at /reload and at logout (all characters' files at once
    from the character list); its own "disable this addon and reload" dialog ends there too. Also False when WoW is
    there and the addon is in none of its folders (removed, or not installed yet: every key of ours would be a game
    key). In doubt: True."""
    roots = wow_roots() if roots is None else roots
    if roots and not any((r / "Interface/AddOns" / n / f"{n}.toc").exists() for r in roots for n in (ADDON, OLD_ADDON)):
        return False
    files = []
    for r in roots:
        for f in r.glob("WTF/Account/*/*/*/AddOns.txt"):
            try:
                files.append((f.stat().st_mtime, f))
            except OSError:
                pass
    if not files:
        return True
    newest = max(t for t, _ in files)
    states = set()
    for t, f in files:
        if newest - t <= 5:                              # (the character list writes them all in the same second)
            try:
                text = f.read_text(errors="replace")
            except OSError:
                continue
            states.update(m.group(1) for m in re.finditer(
                rf"^(?:{re.escape(ADDON)}|{re.escape(OLD_ADDON)}): (enabled|disabled)\s*$", text, re.M))
    return "enabled" in states or not states


def addon_dirs():
    """The installed addon folders (the old name too, until the next update moves it)."""
    out = []
    for r in wow_roots():
        for name in (ADDON, OLD_ADDON):
            d = r / "Interface/AddOns" / name
            if (d / f"{name}.toc").exists():
                out.append(d)
                break
    return out


def addon_compat(d):
    m = re.search(r"^## X-Compat:\s*(\d+)", (d / f"{d.name}.toc").read_text(errors="replace"), re.M)
    return int(m.group(1)) if m else 1


def saved_files():
    out = []
    for d in addon_dirs():
        out += d.parents[2].glob(f"WTF/Account/*/SavedVariables/{ADDON}.lua")
    return out


def note_misfit(log):
    """If the addon's compat number differs from the app's, leave the addon a note in its save file (WoW hasn't loaded
    it yet): it says at login which side to update."""
    mine = local_release().get("compat", 1)
    theirs = [addon_compat(d) for d in addon_dirs()]
    note = "app_older" if theirs and max(theirs) > mine else "addon_older" if any(c != mine for c in theirs) else None
    for f in saved_files():
        old = f.read_text(encoding="utf-8", errors="surrogateescape")
        text = re.sub(r'\n\["misfit"\] = "[a-z_]+",', "", old)
        if note:
            text = re.sub(r"^(WowVoiceDB = \{)", rf'\1\n["misfit"] = "{note}",', text, count=1, flags=re.M)
        if text != old:                               # leave the player's save file alone when nothing changes
            f.write_text(text, encoding="utf-8", errors="surrogateescape")
    if note:
        log(f"addon (compat {theirs}) and app (compat {mine}) don't fit: noted for the addon ({note})")


def wow_age():
    """Seconds since Wow.exe started; None when it is not running."""
    ages = []
    for pid in subprocess.run(["pgrep", "-f", r"[W]ow\.exe"], capture_output=True, text=True).stdout.split():
        age = subprocess.run(["ps", "-o", "etimes=", "-p", pid], capture_output=True, text=True).stdout.strip()
        if age.isdigit():
            ages.append(int(age))
    return max(ages) if ages else None


def auto_update(wow_running, log, wow_just_started=False):
    """Install a newer release now, if WoW hasn't loaded its addons yet. Returns True if the app was updated (it
    restarts itself then). Also brings an older addon in WoW up to the app's own copy: one the last update could not
    reach (the update is done by the version before, and versions up to 0.6.8 left CurseForge copies alone)."""
    if not is_installed_copy():
        return False
    if wow_running() and not wow_just_started:
        age = wow_age()                              # the app restarted after an update, seconds after WoW started
        if age is None or age > FRESH:
            return False
    sync_if_safe(log, wow_just_started)
    try:
        note_misfit(log)
    except Exception as e:
        log(f"compat note failed: {e}")
    info = latest_release()
    if not info or vtuple(info["version"]) <= vtuple(local_release()["version"]):
        return False
    log(f"update: {local_release()['version']} -> {info['version']}")
    try:
        install(info["version"], log, wait_before_addon=0)
    except Exception:
        import traceback
        log("update FAILED (nothing changed; next try at the next start):\n" + traceback.format_exc())
        return False
    restart_app(log)
    return True


def install(version, log, wait_before_addon=10):
    """Install release `version`. Returns its release.json. Raises on failure (nothing half-done in the app: git
    restores the old checkout)."""
    if not is_installed_copy():
        raise RuntimeError("not an installed copy (developer folder): no self-update")
    tag = "v" + version.lstrip("v")
    old = git("rev-parse", "HEAD")
    kept = {k: (ROOT / k).read_bytes() for k in KEEP if (ROOT / k).exists()}
    git("fetch", "-q", "--tags", "origin")
    git("checkout", "-q", "-f", tag)
    try:
        for k, data in kept.items():
            (ROOT / k).write_bytes(data)
        subprocess.run([str(ROOT / "tools/bin/uv"), "pip", "install", "-q", "--python", str(ROOT / "envs/sherpa/bin/python"),
                        "-r", str(ROOT / "envs/requirements-tool.txt")], check=True, capture_output=True,
                       env={"PATH": "/usr/bin:/bin", "HOME": str(Path.home()), "UV_CACHE_DIR": str(ROOT / ".cache/uv"),
                            "UV_PYTHON_INSTALL_DIR": str(ROOT / "tools/python")})
    except Exception:
        git("checkout", "-q", "-f", old)
        raise
    log(f"update: app is now {version}")
    time.sleep(wait_before_addon)                    # the reload that brought the request must be over first
    sync_addons(log)
    return local_release()


def addon_version(d):
    """The version in an addon folder's TOC ("0" when it has none)."""
    try:
        m = re.search(r"^## Version:\s*(\S+)", (d / f"{d.name}.toc").read_text(errors="replace"), re.M)
    except OSError:
        m = None
    return m.group(1) if m else "0"


def sync_if_safe(log, wow_just_started=False):
    """sync_addons, unless WoW may have loaded its addons already (running for longer than FRESH seconds) or this
    is the developer's folder. Never raises. Returns the WoW folders changed."""
    try:
        if not is_installed_copy():
            return []
        age = wow_age()
        if age is not None and age > FRESH and not wow_just_started:
            return []
        return sync_addons(log)
    except Exception as e:
        log(f"addon check failed: {e!r}")
        return []


def sync_addons(log):
    """Bring the addon in every WoW folder up to the app's own copy. A copy that is OLDER is replaced, whoever put it
    there; a newer or equal one is left alone; where there is no addon, none is put. A copy without our marker stays
    without it. Call only while WoW has not loaded its addons. Returns the WoW folders changed."""
    mine = addon_version(ROOT / "addon" / ADDON)
    done = []
    for d in addon_dirs():
        theirs, ours = addon_version(d), (d / MARKER).exists()
        if vtuple(theirs) >= vtuple(mine):
            continue
        if d.name == OLD_ADDON and not ours:         # a folder with our old name that we did not put there
            log(f"update: {d.name} in {d.parents[2].name} is not from the installer: left alone")
            continue
        install_addon(d.parents[2], log, marker=ours)
        log(f"update: addon in {d.parents[2].name}: {theirs} -> {mine}"
            + ("" if ours else " (a copy from CurseForge or put there by hand)"))
        done.append(d.parents[2])
    if done:                                         # the new copy brings its own Setup.lua: the talk button again
        try:
            import talkbutton
            talkbutton.tell_addon(talkbutton.saved_button(), log=log)
        except Exception as e:
            log(f"talk button: the addon could not be told ({e!r})")
    return done


def install_addon(root, log, marker=True):
    """Put the addon into WoW folder `root` (swap in one rename) and move the old name's folder and saved file."""
    addons = root / "Interface/AddOns"
    target, staging, old_dir = addons / ADDON, addons / f"{ADDON}.new", addons / f"{ADDON}.old"
    shutil.rmtree(staging, ignore_errors=True)
    shutil.copytree(ROOT / "addon" / ADDON, staging)
    (staging / MARKER).unlink(missing_ok=True)
    if marker:
        (staging / MARKER).touch()
    shutil.rmtree(old_dir, ignore_errors=True)
    if target.exists():
        target.rename(old_dir)
    staging.rename(target)
    shutil.rmtree(old_dir, ignore_errors=True)
    previous = addons / OLD_ADDON
    if (previous / MARKER).exists():                   # ours under the old name: gone, its data moves along
        shutil.rmtree(previous, ignore_errors=True)
        for sv in root.glob(f"WTF/Account/*/SavedVariables/{OLD_ADDON}.lua"):
            new = sv.with_name(f"{ADDON}.lua")
            if not new.exists():
                shutil.copy2(sv, new)
                log(f"update: saved data moved to the new addon name ({sv.parent.parent.name})")


def restart_app(log):
    """The service is named after the install folder (my-steam-deck-gets-me)."""
    log("update: restarting the app")
    subprocess.Popen(["systemctl", "--user", "--no-block", "restart", ROOT.name])
