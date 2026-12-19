#!/usr/bin/env python3
"""My Steam Deck Gets Me: the installer's window. One window, four steps, each with a check mark when it is done:

  1. World of Warcraft   found by itself, or the player shows its folder
  2. The WoW addon       CurseForge installs it; the window watches WoW's addon folder and comes back to the front
  3. The app             install.sh, with the download shown
  4. Done                how to talk, and where the app's icon is

Python's standard library only (tkinter; SteamOS brings it): it runs before the app's own Python exists.
Started by installer-window.sh. The installer's own copy of the addon (it came from GitHub with the installer) is
offered only when there is no CurseForge app on the Deck or the addon has not arrived after a while."""
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import tkinter as tk
from tkinter import filedialog, font as tkfont, ttk

DIR = Path(__file__).resolve().parent
TITLE = "My Steam Deck Gets Me"
PAGE = "https://www.curseforge.com/wow/addons/my-steam-deck-gets-me"
LINK = "curseforge://install?addonId=1825423"       # CurseForge's own app installs our addon when it gets this
MODEL_MB = 1250
ADDON_WAIT = int(os.environ.get("ADDON_WAIT", "60"))  # seconds CurseForge gets before our own copy is offered
GITHUB = "Install it from GitHub for me"              # the addon came from GitHub with this installer: it is copied
CALM = 0.8      # seconds a fresh page ignores its main button: a double click on Next must not press what comes next
STEPS = ("World of Warcraft", "The WoW addon", "The app", "Done")

BG, SIDE, PANEL = "#232629", "#1b1e20", "#31363b"
TEXT, DIM = "#eff0f1", "#a1a9b1"
BLUE, GREEN, AMBER, RED = "#3daee9", "#2ecc71", "#f67400", "#ed5565"


class Outside:
    """What the window does outside itself: where WoW is, CurseForge, install.sh."""
    log = DIR / ".cache/install.log"

    def __init__(self):
        sys.path.insert(0, str(DIR / "service"))
        import wowfolders                               # the one place that knows where WoW is
        self.finder = wowfolders

    def game_folders(self):
        try:
            return list(self.finder.game_folders())
        except Exception:
            return []

    def addon(self):
        """none = no WoW found, missing = WoW without our addon, there."""
        folders = self.game_folders()
        if not folders:
            return "none"
        there = any((f / "Interface/AddOns/MySteamDeckGetsMe/MySteamDeckGetsMe.toc").is_file() for f in folders)
        return "there" if there else "missing"

    def remember(self, folder):
        try:
            return bool(self.finder.remember(folder))
        except Exception:
            return False

    def pick_folder(self):
        """Starts the desktop's own folder window; None when there is none (then tkinter's is used)."""
        if not shutil.which("kdialog"):
            return None
        return subprocess.Popen(["kdialog", "--title", "Where is World of Warcraft?", "--getexistingdirectory",
                                 str(Path.home())], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)

    def has_curseforge(self):                           # a program on this Deck takes curseforge:// links
        try:
            out = subprocess.run(["xdg-mime", "query", "default", "x-scheme-handler/curseforge"],
                                 capture_output=True, text=True, timeout=5).stdout
        except (OSError, subprocess.SubprocessError):
            return False
        return bool(out.strip())

    def open_curseforge(self):
        try:
            subprocess.Popen(["xdg-open", LINK if self.has_curseforge() else PAGE], stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        except OSError:
            pass

    def install(self, args):
        """Starts install.sh in a group of its own (so Stop ends all of it); everything it says goes to the log."""
        self.log.parent.mkdir(parents=True, exist_ok=True)
        out = open(self.log, "w")
        return subprocess.Popen(["bash", str(DIR / "install.sh"), *args], stdin=subprocess.DEVNULL, stdout=out,
                                stderr=subprocess.STDOUT, start_new_session=True)

    def log_lines(self):
        try:
            return re.sub(r"\x1b\[[0-9;]*m", "", self.log.read_text(errors="replace")).splitlines()
        except OSError:
            return []

    def download_mb(self):
        parts = sorted((DIR / "models/gguf").glob("*/*.part"))
        try:
            return parts[0].stat().st_size // 1048576 if parts else None
        except OSError:
            return None

    def talk_button(self):
        """The talk button, and what it also does in Steam's layout ("" = nothing)."""
        py, tool = DIR / "envs/sherpa/bin/python", DIR / "service/talkbutton.py"

        def ask(*words):
            try:
                return subprocess.run([str(py), str(tool), *words], capture_output=True, text=True, timeout=20).stdout.strip()
            except (OSError, subprocess.SubprocessError):
                return ""
        button = ask("get") or "R4"
        return button, ask("steam", button)


class Wizard:
    def __init__(self, root, outside=None, args=(), show=True):
        self.root, self.out, self.args = root, outside or Outside(), list(args)
        self.step = 0                                   # the step shown
        self.marks = ["now", "later", "later", "later"]
        self.proc = self.picker = None                  # install.sh while it runs; the folder window while it is open
        self.poll = None                                # what the timer calls for the step shown
        self.from_curseforge = self.copied = self.finished = False
        self.waited = 0.0
        self.code = 1                                   # what the program ends with: 0 once the app is installed
        self.fresh = self.focused = 0.0                 # when this page came up, when the window got the focus
        self.show, self.raised = show, 0                # a test keeps the window hidden and counts the calls
        self.build()
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind("<FocusIn>", lambda e: setattr(self, "focused", time.monotonic()) if e.widget is root else None)
        self.page_wow()
        if show:
            self.attention()
        root.after(500, self.tick)

    # ---------------------------------------------------------------- the window
    def build(self):
        r = self.root
        r.title(TITLE)
        r.configure(bg=BG)
        w, h = 820, 580
        r.geometry(f"{w}x{h}+{max(0, (r.winfo_screenwidth() - w) // 2)}+{max(0, (r.winfo_screenheight() - h) // 2)}")
        r.resizable(False, False)
        family = "Noto Sans" if "Noto Sans" in tkfont.families(r) else tkfont.nametofont("TkDefaultFont").actual("family")
        self.f = {"title": (family, 19, "bold"), "big": (family, 14, "bold"), "body": (family, 12),
                  "small": (family, 10), "step": (family, 12), "stepnow": (family, 12, "bold"), "button": (family, 12, "bold")}
        try:
            self.icon = tk.PhotoImage(file=str(DIR / "service/icons/app-128.png"))
            r.iconphoto(True, self.icon)
            self.icon_small = self.icon.subsample(2)
        except tk.TclError:
            self.icon = self.icon_small = None
        try:
            self.tray = tk.PhotoImage(file=str(DIR / "service/icons/on-48.png"))
        except tk.TclError:
            self.tray = None

        side = tk.Frame(r, bg=SIDE, width=250)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        if self.icon_small:
            tk.Label(side, image=self.icon_small, bg=SIDE).pack(pady=(26, 8))
        tk.Label(side, text=TITLE, bg=SIDE, fg=TEXT, font=self.f["stepnow"], wraplength=220).pack(pady=(0, 24))
        self.rows = []
        for name in STEPS:
            row = tk.Frame(side, bg=SIDE)
            row.pack(fill="x", padx=22, pady=7)
            mark = tk.Canvas(row, width=26, height=26, bg=SIDE, highlightthickness=0)
            mark.pack(side="left")
            label = tk.Label(row, text=name, bg=SIDE, fg=DIM, font=self.f["step"], anchor="w")
            label.pack(side="left", padx=10)
            self.rows.append((mark, label))

        main = tk.Frame(r, bg=BG)
        main.pack(side="left", fill="both", expand=True)
        bottom = tk.Frame(main, bg=BG)
        bottom.pack(side="bottom", fill="x", padx=28, pady=22)
        self.left = self.button(bottom, "Cancel", self.close, plain=True)
        self.left.pack(side="left")
        self.main = self.button(bottom, "Next", self.next)
        self.main.pack(side="right")

        pane = tk.Frame(main, bg=BG)
        pane.pack(side="top", fill="both", expand=True, padx=28, pady=(26, 0))
        wrap = 820 - 250 - 56 - 24                  # a little less than the room: tkinter cuts a line that just fits
        self.title = tk.Label(pane, bg=BG, fg=TEXT, font=self.f["title"], anchor="w", justify="left", wraplength=wrap)
        self.title.pack(fill="x")
        self.body = tk.Label(pane, bg=BG, fg=TEXT, font=self.f["body"], anchor="w", justify="left", wraplength=wrap)
        self.body.pack(fill="x", pady=(12, 0))
        self.state_row = tk.Frame(pane, bg=BG)
        self.state_mark = tk.Canvas(self.state_row, width=30, height=30, bg=BG, highlightthickness=0)
        self.state_mark.pack(side="left")
        self.state = tk.Label(self.state_row, bg=BG, fg=TEXT, font=self.f["big"], anchor="w", justify="left", wraplength=wrap - 50)
        self.state.pack(side="left", padx=12)
        style = ttk.Style(r)
        style.theme_use("clam")
        style.configure("Deck.Horizontal.TProgressbar", troughcolor=PANEL, background=BLUE, bordercolor=PANEL,
                        lightcolor=BLUE, darkcolor=BLUE, thickness=14)
        self.bar = ttk.Progressbar(pane, style="Deck.Horizontal.TProgressbar", maximum=100)
        self.note = tk.Label(pane, bg=BG, fg=DIM, font=self.f["small"], anchor="w", justify="left", wraplength=wrap)
        self.extra = tk.Frame(pane, bg=BG)              # the buttons of a step that are not its main one
        self.details = tk.Text(pane, height=5, bg=SIDE, fg=DIM, font=(self.f["small"][0], 9), relief="flat",
                               wrap="word", highlightthickness=0, padx=8, pady=6)
        self.tray_row = tk.Frame(pane, bg=BG)
        if self.tray:
            tk.Label(self.tray_row, image=self.tray, bg=BG).pack(side="left")
        self.tray_text = tk.Label(self.tray_row, bg=BG, fg=TEXT, font=self.f["body"], anchor="w", justify="left", wraplength=wrap - 76)
        self.tray_text.pack(side="left", padx=14)

    def button(self, parent, text, command, plain=False):
        b = tk.Button(parent, text=text, command=command, font=self.f["button"], relief="flat", bd=0, cursor="hand2",
                      padx=22, pady=10, highlightthickness=0, fg=TEXT if plain else "#ffffff",
                      bg=PANEL if plain else BLUE, activebackground="#4d5760" if plain else "#5fc0f0",
                      activeforeground="#ffffff", disabledforeground="#7a8288")
        b.plain = plain
        return b

    def set_main(self, text, command=None, enabled=True):
        """The button at the bottom right: the one thing to press next."""
        self.main.config(text=text, command=lambda: self.pressed(command or self.next), state="normal" if enabled else "disabled",
                         bg=BLUE if enabled else PANEL)

    def pressed(self, command):
        """The main button. Close and Next share one place, so two clicks that were not meant do nothing: one right
        after the page changed, and for Close the click that only brought the window to the front."""
        now = time.monotonic()
        if now - self.fresh < CALM or (command == self.close and now - self.focused < CALM):
            return
        command()

    def draw(self, canvas, kind, size):
        canvas.delete("all")
        a, b, m = 2, size - 2, size / 2
        if kind == "done":
            canvas.create_oval(a, a, b, b, fill=GREEN, outline=GREEN)
            canvas.create_line(size * 0.27, size * 0.53, size * 0.44, size * 0.69, size * 0.74, size * 0.34,
                               fill="#ffffff", width=max(2, size // 9), capstyle="round", joinstyle="round")
        elif kind == "now":
            canvas.create_oval(a, a, b, b, outline=BLUE, width=2)
            canvas.create_oval(m - size * 0.2, m - size * 0.2, m + size * 0.2, m + size * 0.2, fill=BLUE, outline=BLUE)
        elif kind in ("problem", "failed"):
            colour = AMBER if kind == "problem" else RED
            canvas.create_oval(a, a, b, b, fill=colour, outline=colour)
            canvas.create_line(m, size * 0.25, m, size * 0.58, fill="#ffffff", width=max(2, size // 9), capstyle="round")
            canvas.create_oval(m - 1.5, size * 0.70, m + 1.5, size * 0.70 + 3, fill="#ffffff", outline="#ffffff")
        elif kind == "skipped":
            canvas.create_oval(a, a, b, b, outline=DIM, width=2)
            canvas.create_line(size * 0.3, m, size * 0.7, m, fill=DIM, width=2)
        else:                                           # later
            canvas.create_oval(a, a, b, b, outline="#5a6269", width=2)

    def paint_steps(self):
        for i, (mark, label) in enumerate(self.rows):
            self.draw(mark, self.marks[i], 26)
            now = i == self.step
            label.config(fg=TEXT if now or self.marks[i] == "done" else DIM, font=self.f["stepnow" if now else "step"])

    def page(self, title, body):
        """A step's page, empty but for its title and text; the parts are added with say / show_bar / more."""
        for part in (self.state_row, self.bar, self.note, self.extra, self.details, self.tray_row):
            part.pack_forget()
        for child in self.extra.winfo_children():
            child.destroy()
        self.bar.stop()
        self.title.config(text=title)
        self.body.config(text=body)
        self.poll = None
        self.fresh = time.monotonic()
        self.paint_steps()

    def say(self, kind, text, note=""):
        """The step's state: a mark and a line, and small words under it."""
        self.draw(self.state_mark, kind, 30)
        self.state.config(text=text, fg={"done": GREEN, "problem": AMBER, "failed": RED}.get(kind, TEXT))
        self.state_kind, self.state_text = kind, text
        self.note.config(text=note)
        self.state_row.pack_forget(); self.note.pack_forget()
        self.state_row.pack(fill="x", pady=(22, 0), after=self.body)
        if note:
            self.note.pack(fill="x", pady=(8, 0), after=self.bar if self.bar.winfo_manager() else self.state_row)

    def show_bar(self, moving=False, value=0):
        if not self.bar.winfo_manager():
            self.bar.pack(fill="x", pady=(14, 0), after=self.state_row)
        self.bar.stop()
        self.bar.config(mode="indeterminate" if moving else "determinate")
        if moving:
            self.bar.start(14)
        else:
            self.bar["value"] = value

    def hide_bar(self):
        self.bar.stop()
        self.bar.pack_forget()

    def more(self, *buttons):
        """Buttons under the step's state: (text, command) each."""
        for child in self.extra.winfo_children():
            child.destroy()
        self.extra.pack_forget()
        self.more_buttons = {}
        for text, command in buttons:
            b = self.button(self.extra, text, command, plain=True)
            b.pack(side="left", padx=(0, 12))
            self.more_buttons[text] = b
        if buttons:
            self.extra.pack(fill="x", pady=(16, 0))

    def attention(self):
        """Bring the window to the front: it may be behind CurseForge."""
        r = self.root
        self.raised += 1
        if not self.show:
            return
        try:
            r.deiconify()
            r.lift()
            r.attributes("-topmost", True)
            r.after(1500, lambda: r.winfo_exists() and r.attributes("-topmost", False))
            r.focus_force()
        except tk.TclError:
            pass

    def tick(self):
        if self.poll:
            self.poll()
        self.root.after(500, self.tick)

    def done(self, mark="done"):
        self.marks[self.step] = mark
        self.paint_steps()

    def next(self):
        if self.marks[self.step] in ("now", "later"):
            self.marks[self.step] = "done"
        self.step += 1
        self.marks[self.step] = "now"
        (self.page_wow, self.page_addon, self.page_app, self.page_done)[self.step]()

    def close(self):
        if self.proc and self.proc.poll() is None:
            self.stop_install()
        if self.picker and self.picker.poll() is None:
            self.picker.terminate()
        self.root.destroy()

    # ---------------------------------------------------------------- 1. World of Warcraft
    def page_wow(self):
        self.page("Talk instead of typing",
                  "This sets up talking instead of typing in World of Warcraft on your Steam Deck or Steam Machine, in three steps:\n\n"
                  "  1.  Find World of Warcraft.\n"
                  "  2.  Get the WoW addon from CurseForge.\n"
                  "  3.  Install the app (a download of about 1.3 GB).\n\n"
                  "You can remove it any time: the app's icon in the desktop's menu bar has Uninstall.")
        self.wow_found()

    def wow_found(self, picked=None):
        folders = self.out.game_folders()
        if folders:
            self.say("done", "World of Warcraft found!", short(folders[0].parent))
            self.more()
            self.done()
            self.set_main("Next")
            return
        if picked:
            self.say("failed", "There is no World of Warcraft in that folder.",
                     f"{short(picked)}\nIts folder holds a folder such as _forever_ or _retail_.")
        else:
            self.say("problem", "World of Warcraft was not found in the usual places.",
                     "If it is installed, show me its folder: the one named \"World of Warcraft\".")
        self.more(("Show me the folder", self.pick), ("WoW is not installed yet", self.without_wow))
        self.set_main("Next", enabled=False)

    def pick(self):
        if self.picker and self.picker.poll() is None:
            return
        self.picker = self.out.pick_folder()
        if self.picker is None:                         # no desktop folder window: tkinter's own
            self.picked(filedialog.askdirectory(parent=self.root, initialdir=str(Path.home()), title="Where is World of Warcraft?"))
        else:
            self.poll = self.watch_picker

    def watch_picker(self):
        if self.picker.poll() is None:
            return
        self.poll = None
        self.picked((self.picker.communicate()[0] or "").strip())
        self.attention()

    def picked(self, folder):
        if folder:
            self.out.remember(folder)
            self.wow_found(picked=folder)

    def without_wow(self):
        self.marks[0] = "skipped"
        self.next()

    # ---------------------------------------------------------------- 2. the WoW addon
    def page_addon(self):
        state = self.out.addon()
        if state == "none":
            self.page("The WoW addon", "The app needs its addon in WoW, \"" + TITLE + "\".")
            self.say("skipped", "Skipped: World of Warcraft was not found.",
                     "Install Battle.net and WoW, then start this installer again: it adds the addon then.")
            self.done("skipped")
            self.set_main("Next")
        elif state == "there":
            self.page("The WoW addon", "The app needs its addon in WoW, \"" + TITLE + "\".")
            self.say("done", "The addon is already in WoW.", "The app keeps it up to date by itself.")
            self.done()
            self.set_main("Next")
        elif self.out.has_curseforge():
            self.page("The WoW addon",
                      "The app needs its addon in WoW, \"" + TITLE + "\". It comes from CurseForge, next to your other addons.\n\n"
                      "Press the button: CurseForge opens and installs the addon by itself. "
                      "This window comes back when the addon is in WoW.")
            self.set_main("Install from CurseForge", self.ask_curseforge)
        else:                                           # a failure already: nothing here takes CurseForge's link
            self.page("The WoW addon",
                      "The app needs its addon in WoW, \"" + TITLE + "\".\n\n"
                      "The CurseForge app was not found on this device. That is fine: this installer can put the addon "
                      "into WoW itself, and the app keeps it up to date.")
            self.say("problem", "No CurseForge app found.", "You do use CurseForge? Open the addon's page and install it from there.")
            self.more(("Open CurseForge's page", self.ask_curseforge))
            self.set_main("No CurseForge, install it from GitHub for me", self.copy_addon)

    def again(self):
        return "Try CurseForge again" if self.out.has_curseforge() else "Open CurseForge's page"

    def ask_curseforge(self):
        app = self.out.has_curseforge()
        self.details.pack_forget()
        self.out.open_curseforge()
        self.waited = 0.0
        self.say("now", "Waiting for CurseForge ...",
                 "CurseForge is installing the addon by itself. This takes a few seconds." if app
                 else "On CurseForge's page, press Install. This window notices when the addon is in WoW.")
        self.show_bar(moving=True)
        self.more(*([] if app else [(GITHUB, self.copy_addon)]))
        self.set_main("Waiting for CurseForge ...", enabled=False)
        self.poll = self.watch_addon

    def watch_addon(self):
        if self.out.addon() == "there":
            self.from_curseforge = not self.copied
            self.poll = None
            self.hide_bar()
            self.say("done", "Installed!", "The addon is in WoW, from " + ("GitHub." if self.copied else "CurseForge."))
            self.more()
            self.done()
            self.set_main("Next")
            self.attention()
            return
        self.waited += 0.5
        if self.waited == ADDON_WAIT:                   # only now: something is in the way
            self.hide_bar()
            self.say("problem", "The addon is not in WoW yet.",
                     "Is CurseForge open, and does it show World of Warcraft among your games? "
                     "If it doesn't work out, this installer puts the addon into WoW itself.")
            self.more((self.again(), self.ask_curseforge), (GITHUB, self.copy_addon))
            self.attention()

    def copy_addon(self):
        self.copied = True
        self.poll = None
        self.more()
        self.say("now", "Installing the addon from GitHub ...")
        self.show_bar(moving=True)
        self.set_main("Installing ...", enabled=False)
        self.proc = self.out.install(["--only-addon"])
        self.poll = self.watch_copy

    def watch_copy(self):
        if self.proc.poll() is None:
            return
        self.proc = None
        if self.out.addon() == "there":
            self.watch_addon()
            return
        self.poll = None
        self.copied = False
        self.hide_bar()
        self.say("failed", "The addon could not be put into WoW.", f"Everything the installer wrote: {short(self.out.log)}")
        self.more((self.again(), self.ask_curseforge), (GITHUB, self.copy_addon))
        self.show_details()
        self.set_main("Next", enabled=False)

    # ---------------------------------------------------------------- 3. the app
    def page_app(self):
        self.page("The app",
                  "Now the app itself.\n\n"
                  "  •  It downloads about 1.3 GB (the speech model). That can take a few minutes.\n"
                  f"  •  Everything goes into {short(DIR)}. No password is needed.\n"
                  "  •  The app starts with your device and sleeps until Battle.net or WoW runs.")
        self.set_main("Install", self.start_install)

    def start_install(self):
        args = self.args + (["--no-addon"] if self.from_curseforge or self.copied else [])
        self.details.pack_forget()
        self.more()
        self.say("now", "Starting ...")
        self.show_bar(value=1)
        self.set_main("Installing ...", enabled=False)
        self.left.config(text="Stop", command=self.stop_pressed)
        self.proc = self.out.install(args)
        self.poll = self.watch_install

    def where(self):
        """The step install.sh is at: (number, name), from the last "== N/5 name" line of its log."""
        step, name = 0, "Starting"
        for line in self.out.log_lines():
            m = re.match(r"== (\d)/\d (.*)$", line)
            if m:
                step, name = int(m.group(1)), m.group(2)
        return step, name

    def watch_install(self):
        step, name = self.where()
        if self.proc.poll() is None:
            pct = {0: 1, 1: 3, 2: 6, 3: 12, 4: 92}.get(step, 96)
            text = f"Step {step} of 5: {name}" if step else "Starting ..."
            mb = self.out.download_mb()
            if step == 3 and mb is not None:
                pct = min(91, 12 + 80 * mb // MODEL_MB)
                text = f"Step 3 of 5: downloading the speech model, {mb} of about {MODEL_MB} MB"
            self.say("now", text)
            self.show_bar(value=pct)
            return
        code, self.proc, self.poll = self.proc.returncode, None, None
        self.left.config(text="Cancel", command=self.close)
        self.hide_bar()
        if code == 0:
            self.finished, self.code = True, 0
            self.say("done", "Installed!", "The app is running. It sleeps until Battle.net or WoW starts.")
            self.done()
            self.set_main("Next")
        else:
            self.code = code
            self.say("failed", f"It stopped at step {step} of 5: {name}.",
                     "Nothing is broken. Once the cause is fixed, press Try again: it skips what is already there.\n"
                     f"Everything it wrote: {short(self.out.log)}")
            self.show_details()
            self.set_main("Try again", self.start_install)
        self.attention()

    def show_details(self):
        self.details.config(state="normal")
        self.details.delete("1.0", "end")
        self.details.insert("1.0", "\n".join(l for l in self.out.log_lines() if l.strip()) [-1500:])
        self.details.see("end")
        self.details.config(state="disabled")
        self.details.pack(fill="x", pady=(12, 0))

    def stop_install(self):
        try:
            os.killpg(self.proc.pid, signal.SIGTERM)
        except (OSError, AttributeError):
            pass
        try:
            self.proc.wait(timeout=5)
        except Exception:
            pass
        self.proc = None

    def stop_pressed(self):
        self.poll = None
        self.stop_install()
        self.left.config(text="Cancel", command=self.close)
        self.hide_bar()
        self.say("problem", "Stopped. Nothing is broken.", "Press Install to go on: it skips what is already there.")
        self.set_main("Install", self.start_install)

    # ---------------------------------------------------------------- 4. done
    def page_done(self):
        button, busy = self.out.talk_button()
        text = (f"  1.  Start Battle.net and WoW. \"Voice ready\" appears shortly after you enter the world.\n"
                f"  2.  Hold {button}, speak, let go. Press {button} twice to choose who hears you.\n"
                f"  3.  Another talk button? Press {button} twice, then Options > Talk button.")
        if busy:
            text += (f"\n\nNote: {busy} Both happen while you talk. Pick another talk button in the game, or clear {button} "
                     "in Steam: your WoW / Battle.net entry > Controller settings > Edit layout > Back grip buttons.")
        if self.marks[0] == "skipped":
            text += ("\n\nWoW was not found on this device. Install Battle.net and WoW first, then start this installer "
                     "again: it adds the addon then.")
        self.page("You are done!", text)
        self.tray_text.config(text="This icon is in the desktop's menu bar now. It shows what the app is doing, "
                                   "and pauses, restarts, quits or uninstalls it.")
        self.tray_row.pack(fill="x", pady=(22, 0))
        self.done()
        self.left.pack_forget()
        self.set_main("Close", self.close)


def short(path):
    """A folder as a person reads it: ~ for the home folder."""
    path, home = str(path), str(Path.home())
    return "~" + path[len(home):] if path.startswith(home + "/") else path


def main():
    root = tk.Tk(className="my-steam-deck-gets-me")
    wizard = Wizard(root, args=sys.argv[1:])
    root.mainloop()
    sys.exit(wizard.code)


if __name__ == "__main__":
    main()
