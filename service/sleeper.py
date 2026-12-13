#!/usr/bin/env python3
"""Runs the dictation tool (wowvoice.py) only while Battle.net or WoW runs.

While neither runs, nothing is loaded: no microphone, no speech model, no CPU. The sleeper waits in the kernel:
  wake   Linux's inotify reports that the Battle.net launcher, Battle.net.exe or Wow.exe was OPENED (Proton opens
         the .exe to start it). The sleeper then checks that one of them really runs (Battle.net also opens Wow.exe
         to update or scan it) and starts the tool; the model is loaded long before you're in the game.
  sleep  pidfds report when those processes exit. When none is left for GRACE seconds (Battle.net restarts itself
         during updates; its launcher exits after starting Battle.net.exe), the tool is stopped: the microphone and
         the model's memory are freed.
The systemd user service (my-steam-deck-gets-me.service) starts this file; arguments are passed on to wowvoice.py.
Log: ~/my-steam-deck-gets-me/.cache/service.log, lines marked "sleeper:".
"""

import os
import re
import select
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

from inotify import IN_OPEN, Inotify

HERE = Path(__file__).resolve().parent
STEAM = Path.home() / ".local/share/Steam"
EXES = (b"battle.net launcher.exe", b"battle.net.exe", b"wow.exe")
GRACE = 20                  # seconds without Battle.net/WoW before the tool is stopped
CONFIRM = 10                # seconds an opened .exe may take to show up as a running process
POLL = 10                   # fallback only: no folder to watch was found


def log(msg):
    print(time.strftime("%H:%M:%S"), "sleeper:", msg, flush=True)


def watch_folders():
    """The folders holding the Battle.net launcher (from Steam's shortcuts, or where wowfolders.py finds it) and
    WoW's game folders (_forever_, _retail_, ...), wherever WoW is: Steam, Lutris, a folder the player showed."""
    import wowfolders
    folders = set()
    for vdf in STEAM.glob("userdata/*/config/shortcuts.vdf"):
        for m in re.finditer(rb'(/[^"\x00]*?Battle\.net Launcher\.exe)', vdf.read_bytes()):
            folders.add(Path(m.group(1).decode(errors="replace")).parent)
    folders.update(wowfolders.battlenet_folders())
    folders.update(wowfolders.game_folders())
    return sorted(f for f in folders if f.is_dir())


def running():
    """PIDs of Battle.net / WoW processes (Wine shows the Windows path in the command line)."""
    pids = []
    for p in Path("/proc").iterdir():
        if not p.name.isdigit():
            continue
        try:
            cmd = (p / "cmdline").read_bytes().replace(b"\0", b" ").lower()
        except OSError:
            continue
        if any(e in cmd for e in EXES) and not cmd.startswith((b"pgrep", b"grep")):
            pids.append(int(p.name))
    return pids


def wait_for_start():
    folders = watch_folders()
    ino = Inotify()
    try:
        for f in folders:
            ino.watch(f, IN_OPEN)
        log("asleep; waiting for Battle.net or WoW (" + (", ".join(map(str, folders)) or f"no folders found: "
                                                          f"checking every {POLL} s") + ")")
        while True:
            if running():                               # (also covers a start between the scan and the watch)
                return
            for _folder, name, _mask in ino.read(None if folders else POLL):
                if name.lower().encode() not in EXES:
                    continue
                deadline = time.monotonic() + CONFIRM
                while time.monotonic() < deadline:
                    if running():
                        log(f"woke: {name} was opened")
                        return
                    time.sleep(0.5)
                log(f"{name} was opened, but nothing runs: back to sleep")
                break
    finally:
        ino.close()


def wait_until_gone(child):
    """Returns "gone" when Battle.net and WoW have been closed for GRACE s, "child" when the tool itself exited."""
    child_fd = os.pidfd_open(child.pid)
    try:
        while True:
            pids = running()
            if not pids:
                if select.select([child_fd], [], [], GRACE)[0]:
                    return "child"
                if not running():
                    return "gone"
                continue
            fds = []
            for pid in pids:
                try:
                    fds.append(os.pidfd_open(pid))
                except OSError:                         # already gone
                    pass
            try:
                ready = select.select(fds + [child_fd], [], [])[0]     # sleeps until one of them exits
            finally:
                for fd in fds:
                    os.close(fd)
            if child_fd in ready:
                return "child"
    finally:
        os.close(child_fd)


def stop(child):
    child.terminate()                                   # the tool restores the game sound and closes the mic
    try:
        child.wait(timeout=8)
    except subprocess.TimeoutExpired:
        child.kill()
        child.wait()


def steam_pids():
    out = subprocess.run(["pgrep", "-x", "steam"], capture_output=True, text=True).stdout
    return [int(pid) for pid in out.split()]


def drop_camera_lock(settle=0):
    """Installs from before the wheel stayed open by itself have a "camera lock" in Steam's controller layout: a mode
    shift on the talk button, put there by the installer, that kept the right stick from the camera while the button
    was held. The addon holds the camera now, so the lock only gets in the way (no camera while you talk): take it
    off, once. No Steam process may exist while its file is written, and in Game Mode Steam always runs, so this
    waits in the kernel (pidfds, no polling) for Steam to exit and writes in that moment, without a wait: Steam is
    away about 7 s in a switch from Game Mode to the desktop, but only about 1 s in a switch back, and at a start
    of the Deck the app is up about 2 s before Steam (measured 2026-12-12; a 3 s wait missed the last two). That
    may be days away, and nothing is lost until then. steam_modeshift.py does the work and keeps a dated copy of
    the layout."""
    try:
        import steam_modeshift as layout
        import updater
        told = False
        updater.sync_if_safe(log)                       # an older addon in WoW (CurseForge's copy) is updated first
        while True:
            locks = {f: sorted(layout.camera_locks(f.read_text(encoding="utf-8"))) for f in layout.layout_files()}
            files = [f for f in locks if locks[f]]
            if not files:
                return
            button = ", ".join(sorted({b for f in files for b in locks[f]}))
            if max((updater.addon_compat(d) for d in updater.addon_dirs()), default=1) < 2:
                log(f"Steam's layout has the old camera lock on {button}: it stays, the addon in WoW is an older "
                    "one that still needs it")               # (looked at again at the app's next start)
                return
            pids = steam_pids()
            if pids:
                if not told:
                    told = True
                    log(f"Steam's layout still has the old camera lock on {button}: "
                        "it comes off the next time Steam is closed")
                fds = []
                for pid in pids:
                    try:
                        fds.append(os.pidfd_open(pid))
                    except OSError:
                        pass                            # gone already
                while fds:
                    for fd in select.select(fds, [], [])[0]:
                        os.close(fd)
                        fds.remove(fd)
                time.sleep(settle)
                continue
            time.sleep(settle)
            if steam_pids():
                continue
            for f in files:
                copy = layout.remove_from_file(f)
                if copy:
                    log(f"the old camera lock is off {button} in Steam's layout (the wheel no longer needs it). "
                        f"The layout as it was: {copy}")
                else:                                   # (never seen; without this it would try for ever)
                    raise RuntimeError(f"nothing was removed from {f.name}")
    except Exception as e:                              # never a reason for the app not to run
        log(f"old camera lock: left as it is ({e!r})")


def main():
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    try:
        import migrate
        migrate.run(log)                                # one-time steps at a new version's first start
    except Exception as e:                              # never a reason for the app not to run
        log(f"migration: skipped ({e!r})")
    threading.Thread(target=drop_camera_lock, daemon=True).start()
    child, delay = None, 5
    try:
        while True:
            wait_for_start()
            child = subprocess.Popen([sys.executable, "-u", str(HERE / "wowvoice.py"), *sys.argv[1:]])
            log(f"tool started (pid {child.pid})")
            started = time.monotonic()
            if wait_until_gone(child) == "child":
                delay = 5 if time.monotonic() - started > 120 else min(delay * 2, 300)   # crash loop: back off
                log(f"tool exited (code {child.wait()}); starting it again in {delay} s")
                child = None
                time.sleep(delay)
                continue
            log("Battle.net and WoW are closed: stopping the tool")
            stop(child)
            child = None
    finally:
        if child is not None and child.poll() is None:
            stop(child)


if __name__ == "__main__":
    main()
