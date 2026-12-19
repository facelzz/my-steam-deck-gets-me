# Installation

It takes about 10 minutes, mostly the 1.3 GB speech model download. No password is needed and nothing is installed
system-wide: everything goes into one folder, `~/my-steam-deck-gets-me`.

Install WoW Forever first (Battle.net as a non-Steam game with Proton).

## 1. Download the installer and double-click it

Switch to **Desktop Mode** (Steam menu → **Power** → **Switch to Desktop**), open this page in the browser there and
download **[Install-My-Steam-Deck-Gets-Me.desktop](https://github.com/yerenutku/my-steam-deck-gets-me/releases/latest/download/Install-My-Steam-Deck-Gets-Me.desktop)**.

Open your Downloads folder and double-click the file. SteamOS asks once whether to start it: choose **Continue**.
You don't have to change the file's permissions.

One window opens and walks you through it. Each step gets a check mark when it is done, and **Next** takes you
to the following one. You can close the window at any time; starting the installer again goes on where it stopped.

## 2. The steps in the window

**World of Warcraft.** The installer looks for WoW in Steam (every library, also on an SD card), Lutris, Bottles,
Heroic and plain Wine folders, and reads where Battle.net itself says the game is. If it finds nothing, press
**Show me the folder** and pick the one named `World of Warcraft`. The app remembers it.

**The WoW addon.** It comes from CurseForge, next to your other addons. Press **Install from CurseForge**: the
CurseForge app opens and installs
[My Steam Deck Gets Me](https://www.curseforge.com/wow/addons/my-steam-deck-gets-me) by itself, in a few seconds.
The installer's window comes back to the front with **Installed!** as soon as the addon is in WoW.

Only when that doesn't work out, the window offers more:

- **No CurseForge app on your Deck:** press **No CurseForge, install it from GitHub for me**. The installer puts the
  addon into WoW itself.
- **The addon has not arrived after a minute:** try CurseForge again. Is it open, and does it show World of Warcraft
  among your games? Or press **Install it from GitHub for me**.

Either way the app keeps the addon up to date by itself, when Battle.net or WoW starts. CurseForge doesn't notice
that and may still offer the same update later: pressing it does no harm.

**The app.** Press **Install**. The window shows the download (about 1.3 GB) and the steps. **Stop** ends it; nothing
breaks, and **Install** goes on where it stopped.

**Done.** The last page tells you how to talk and shows the app's icon, which is in the desktop's menu bar from
then on.

## Try it

Start Battle.net and WoW. Once you enter the world, hold **R4**, say "anyone want to run Deadmines", then let go.
The text appears in a box under the chat and is sent after a 2-second countdown (**B** throws it away).

Press **R4** twice to open the wheel and choose who hears you. Aim with the right stick and let it go back to pick.
Or keep the second press held, aim, and let go to pick. **R4** or **B** closes the wheel without a pick.

Names come from your game: friends, guild, group, quests, bags and vendors. The first time, the addon asks you
to reload once (the wheel → Commands → Refresh context); after that it keeps them fresh.

The app sleeps until you start Battle.net or WoW: no microphone, no speech model, no CPU until then. While you play,
the microphone opens at your first press and closes after 2 minutes without use.

## Your talk button

It is **R4** at first. To change it: press it twice, then **Options → Talk button**, and pick **L4**, **R4**, **L5**
or **R5**. The new button works at once.

The app reads the button from the controller itself (the Deck's, or a Steam Controller). If the button you pick also does something in Steam's controller
layout (a mouse click, for example), both happen while you talk, and the addon tells you so when you pick it. Choose
another button, or clear that one in Steam: your WoW / Battle.net entry → **Controller settings** → **Edit layout** →
**Back grip buttons**. The app never changes what your buttons do in Steam.

## The icon in the menu bar

In Desktop Mode the app has an icon in the menu bar. Its menu shows what the app is doing and lets you **Pause**,
**Restart** or **Quit** it. After Quit, the app is back when the Deck or Steam Machine restarts, or when you start
**My Steam Deck Gets Me** from the app menu. **Uninstall** removes the app from your device, after asking once.
Game Mode has no menu bar; the app runs there all the same.

## Coming from an older version?

You don't have to do anything. The app updates itself, and the addon too, when Battle.net starts.

- **The wheel** now opens with a double press and stays open by itself. It no longer listens: hold your talk button
  to talk, as always.
- **The "camera lock".** Older versions set up a mode shift in Steam's controller layout, so that aiming on the wheel
  did not turn your camera. The addon keeps the camera still by itself now. The app takes the old lock off the next
  time Steam is closed: a switch between Game Mode and Desktop Mode, or a restart of the Deck, is enough. From then
  on your right stick looks around while you talk.
  The app keeps a copy of your layout as it was in `~/my-steam-deck-gets-me/backups/`. Nothing else in your layout is touched.
  `bash ~/my-steam-deck-gets-me/restore-controller-layout.sh` puts your original layout back (with Steam closed).
- **Your talk button** stays the one you had.

## Rather use the terminal?

In Desktop Mode, open **Konsole** and run:

```bash
git clone https://github.com/yerenutku/my-steam-deck-gets-me.git ~/my-steam-deck-gets-me && bash ~/my-steam-deck-gets-me/install.sh
```

It does the same without windows and is safe to run again. Options: `--no-addon` (you get the addon from
CurseForge), `--only-addon` (copy the addon into WoW, nothing else), `--no-service` (no autostart, no menu-bar icon),
`--button L4` (set the talk button). WoW in an unusual place? Show it once:
`python3 ~/my-steam-deck-gets-me/service/wowfolders.py set "/the/folder/named/World of Warcraft"`.

## Troubleshooting

- The menu-bar icon: grey = paused, red mark = the app stopped by itself. Its menu has **Restart** and **Show the log**.
- Status and errors: `systemctl --user status my-steam-deck-gets-me` and `~/my-steam-deck-gets-me/.cache/service.log`.
- Restart: `systemctl --user restart my-steam-deck-gets-me`. Never start a second copy by hand.
- "No contact with the tool" in WoW's chat: the app isn't running; check the lines above.
- The talk button does nothing: the addon is missing or switched off in WoW (the app then presses no keys at all).

## Uninstall

In Desktop Mode: click the icon in the menu bar, then **Uninstall**. One window asks if you are sure. It then removes
the app, its autostart, the menu-bar icon, the folder `~/my-steam-deck-gets-me` (the speech model, your settings, your names list
and your saved dictations) and the addon it copied into WoW. This can't be undone; to use the app again, run the
installer again. An addon that came from CurseForge is removed in CurseForge.

Or in a terminal, which asks before deleting `~/my-steam-deck-gets-me`:

```bash
bash ~/my-steam-deck-gets-me/uninstall.sh
```
