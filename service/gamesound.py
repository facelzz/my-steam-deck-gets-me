#!/usr/bin/env python3
"""WoW's own sound: down while the player talks (R4 held), back up after, and never left down.

Why "never left down" needs care: WirePlumber saves every app's volume and gives it back at the app's next start. If
the sound goes down and can't come back up (the Deck was powering off, 2026-12-11; a crash), WoW starts at 8 % from
then on. The Deck's volume buttons, WoW's sliders, a restart, even uninstalling don't undo that. So:
  repair   each new WoW audio stream is checked once; one that starts at a left-down level goes back to the player's
           last normal level (kept in .cache/wow_volume.json; 100 % when unknown)
  prevent  no turning down while the Deck is shutting down or after the app was told to stop
  rescue   any touch of the Deck's volume buttons puts a WoW stream that is that low back up, also while R4 is held (a
           missed release of R4 is one way to get stuck; user, 2026-12-11)
Otherwise a low level the player picks while playing is respected (only the first look at a stream repairs).

Uninstaller:  python3 service/gamesound.py --reset
"""

import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

CACHE = Path(__file__).resolve().parent.parent / ".cache"
WOW = "World of Warcraft"
DUCK = 0.08                  # 8 % of the current level (user: "5-10 %")
STUCK = 12                   # %: a stream that STARTS this low was left down by us (8 % of at most 150 %)
SETTLE = 1.0                 # seconds until WirePlumber has given a new stream its saved volume
ENV = {**os.environ, "LC_ALL": "C"}


def run(*cmd, timeout=2):
    """(worked, output) of a command; never raises."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=ENV)
    except (OSError, subprocess.TimeoutExpired):
        return False, ""
    return r.returncode == 0, r.stdout


def shutting_down():
    return run("systemctl", "is-system-running")[1].strip() == "stopping"


class Ducker:
    """duck() / restore() around talking; watch() repairs a sound level left down. Finds WoW's audio stream by name;
    without it, the whole output is lowered instead. The levels are also kept in a file while the sound is down, so
    a crash while talking is undone at the next start."""

    def __init__(self, log, enabled=True, cache=CACHE):
        self.log, self.enabled = log, enabled
        self.state, self.normal_file = cache / "duck_state.json", cache / "wow_volume.json"
        self.saved = None                             # the levels to go back to, while the sound is down
        self.checked = set()                          # streams that had their first look
        self.volume = None                            # the Deck's volume as last seen (None: not looked yet)
        self.lock = threading.RLock()                 # gestures, the watch thread and the shutdown all come here
        self.closed, self.subscription = False, None
        self.restore()                                # left over from a crash?

    # ---- WoW's streams
    @staticmethod
    def streams():
        """[(number, level in %)], or None when the sound system doesn't answer."""
        ok, out = run("pactl", "-f", "json", "list", "sink-inputs")
        try:
            listed = json.loads(out or "[]") if ok else None
        except ValueError:
            listed = None
        if listed is None:
            return None
        found = []
        for st in listed:
            props = st.get("properties", {})
            who = " ".join(str(props.get(k, "")) for k in ("application.name", "application.process.binary",
                                                           "media.name", "node.name")).lower()
            if WOW.lower() in who:
                pct = [int(v["value_percent"].rstrip("%")) for v in st.get("volume", {}).values()] or [100]
                found.append((st["index"], max(pct)))
        return found

    @staticmethod
    def set_level(idx, pct):
        return run("pactl", "set-sink-input-volume", str(idx), f"{pct}%")[0]

    # ---- the player's normal level
    def normal(self):
        try:
            return max(STUCK + 1, int(json.loads(self.normal_file.read_text())["normal"]))
        except (OSError, ValueError, KeyError, TypeError):
            return 100

    def remember_normal(self, pct):
        if pct > STUCK and pct != self.normal():
            self._write(self.normal_file, {"normal": pct})

    @staticmethod
    def _write(path, data):
        try:
            path.write_text(json.dumps(data))
        except OSError:
            pass

    # ---- repair
    def _first_look(self, streams):
        """Puts streams not seen before back up if they start at a left-down level; returns the streams as they are
        now."""
        out = []
        for idx, pct in streams:
            if idx not in self.checked:
                if pct > STUCK:
                    self.checked.add(idx)
                else:
                    up = self.normal()
                    if self.set_level(idx, up):
                        self.log(f"sound repaired: WoW's audio stream {idx} was left at {pct} % -> {up} %")
                        self.checked.add(idx)
                        pct = up
            out.append((idx, pct))
        return out

    def check(self):
        with self.lock:
            if self.saved is None and not self.closed:    # (while talking it's low on purpose)
                self._first_look(self.streams() or [])

    def volume_touched(self):
        """The output changed somehow: if it is its VOLUME, the player turned it (maybe because WoW is silent)."""
        with self.lock:
            now, before = self._master(), self.volume
            if now is None or now == before:
                return                                # its state changed (playing, idle), not its volume
            self.volume = now
            if before is None or self.closed:
                return
            if self.saved is not None:
                self.log("volume touched while the sound was down: back up")
                self.restore()
            for idx, pct in self.streams() or []:
                if pct <= STUCK and self.set_level(idx, self.normal()):
                    self.checked.add(idx)
                    self.log(f"volume touched: WoW's audio stream {idx} was at {pct} % -> {self.normal()} %")

    def watch(self):
        """Check WoW's sound whenever an audio stream appears (PipeWire tells us: no polling while playing)."""
        threading.Thread(target=self._watch, daemon=True).start()

    def _watch(self):
        while not self.closed:
            try:
                self.subscription = subprocess.Popen(["pactl", "subscribe"], stdout=subprocess.PIPE,
                                                     stderr=subprocess.DEVNULL, text=True, env=ENV)
            except OSError:
                return
            self.volume_touched()                     # (the first look only notes the volume)
            self.check()                              # WoW already plays
            for line in self.subscription.stdout:
                if "'new' on sink-input" in line:
                    time.sleep(SETTLE)
                    self.check()
                elif "'change' on sink #" in line:
                    self.volume_touched()
            self.subscription.wait()
            time.sleep(10)                            # the sound system restarted

    # ---- down while talking, up after
    def duck(self):
        with self.lock:
            if not self.enabled or self.closed or self.saved is not None or shutting_down():
                return
            streams = self.streams()
            if streams is None:
                return
            if streams:
                streams = self._first_look(streams)
                self.remember_normal(max(pct for _, pct in streams))
                self.log(f"sound down: WoW's audio stream(s) {streams} -> {round(DUCK * 100)} %")
                self.saved = {"streams": streams}
                self._write(self.state, self.saved)
                for idx, pct in streams:
                    self.set_level(idx, max(1, round(pct * DUCK)))
                return
            vol = self._master()                      # WoW's stream not found: the whole output, after the beep
            if vol is None:
                return
            self.log(f"sound down: WoW's audio stream not found -> system volume {vol} -> {round(DUCK * 100)} %")
            self.saved = {"master": vol}
            self._write(self.state, self.saved)
            time.sleep(0.15)
            self._set_master(vol * DUCK)

    def restore(self):
        with self.lock:
            saved, crashed = self.saved, False
            if saved is None and self.state.exists():
                try:
                    saved, crashed = json.loads(self.state.read_text()), True
                    self.log(f"restoring the game volume left down by a crash: {saved}")
                except (OSError, ValueError):
                    pass
            if not saved:
                self.state.unlink(missing_ok=True)
                return
            streams = self.streams()
            playing = {idx for idx, _ in streams or []}
            for idx, pct in saved.get("streams", []):
                if idx not in playing and (crashed or streams is not None):
                    continue                          # gone (after a reboot its number can be another app's)
                if not any(self.set_level(idx, pct) for _ in range(3)):
                    self.checked.discard(idx)         # still down: the next look repairs it
                    self.log(f"sound NOT back up (stream {idx}): repaired at the next chance")
            if "master" in saved:
                now = self._master()                  # after a crash the player may have turned it up already
                if not crashed or (now is not None and now <= saved["master"] * DUCK + 0.02):
                    self._set_master(saved["master"])
            self.saved = None
            self.state.unlink(missing_ok=True)
            if streams and not crashed:
                before = {idx for idx, _ in saved.get("streams", [])}     # WoW opened a new one meanwhile?
                self._first_look([st for st in streams if st[0] not in before])

    @staticmethod
    def _master():
        try:
            return float(run("wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@")[1].split()[1])
        except (ValueError, IndexError):
            return None

    def _set_master(self, vol):
        run("wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", f"{vol:.3f}")
        self.volume = self._master()                  # our own change is not a touch

    def close(self):
        """The app stops: the sound back up, and it stays up."""
        with self.lock:
            self.closed = True
            self.restore()
        if self.subscription is not None:
            self.subscription.kill()


def reset():
    """Uninstalling: leave WoW's saved volume normal. WirePlumber only changes it for a stream that plays, so when WoW
    is closed a silent one plays under WoW's name for a moment."""
    silence, ducker = None, Ducker(print)
    try:
        if not ducker.streams():
            # WirePlumber files a volume under media.role, application.id or application.name, whichever comes first:
            # WoW has only a name, so the stand-in must not have the other two (null removes one)
            props = f'{{ application.name = "{WOW}", node.name = "{WOW}", media.role = null, application.id = null }}'
            silence = subprocess.Popen(["pw-cat", "--playback", "--raw", "-P", props, "/dev/zero"],
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            time.sleep(SETTLE)
        ducker.check()
        time.sleep(2)                                 # WirePlumber saves a moment later
    except OSError:
        pass
    finally:
        if silence is not None:
            silence.terminate()
            silence.wait()


if __name__ == "__main__":
    if sys.argv[1:] == ["--reset"]:
        reset()
