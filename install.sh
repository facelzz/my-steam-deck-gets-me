#!/bin/bash
# My Steam Deck Gets Me: installer.
# Easiest: double-click "Install My Steam Deck Gets Me.desktop": a window opens and runs this for you.
# Or, in Desktop Mode, in Konsole:
#   git clone https://github.com/yerenutku/my-steam-deck-gets-me.git ~/my-steam-deck-gets-me && bash ~/my-steam-deck-gets-me/install.sh
# Safe to run again (it skips what is already there). No root password needed. Everything stays in ~/my-steam-deck-gets-me,
# except three small files in your own folders: the autostart, the menu-bar icon's autostart and the app-menu entry
# (the uninstaller removes them).
# Options: --no-addon (don't copy the WoW addon: you get it from CurseForge), --only-addon (copy the addon into WoW
#          and nothing else), --no-service (don't set up the autostart and the menu-bar icon), --button L4 (set the
#          talk button here; without it the button stays what it is, R4 at first. You change it in the game: press
#          it twice > Options > Talk button).
# WoW is found wherever it is (service/wowfolders.py: Steam, Lutris, Bottles, another drive). If it is not, show it:
#   python3 ~/my-steam-deck-gets-me/service/wowfolders.py set "/the/folder/named/World of Warcraft"
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ADDON=1; SERVICE=1; BUTTON=""; ONLY_ADDON=0
while [ $# -gt 0 ]; do
  case "$1" in
    --no-addon) ADDON=0 ;;
    --only-addon) ONLY_ADDON=1 ;;
    --no-service) SERVICE=0 ;;
    --button) BUTTON="${2:-none}"; if [ $# -gt 1 ]; then shift; fi ;;
    --button=*) BUTTON="${1#--button=}"; BUTTON="${BUTTON:-none}" ;;
    *) echo "unknown option: $1"; exit 2 ;;
  esac
  shift
done
BUTTON="${BUTTON^^}"
case "$BUTTON" in
  ""|L4|R4|L5|R5) ;;
  *) echo "--button must be L4, R4, L5 or R5"; exit 2 ;;
esac
step() { printf '\n\033[1;36m== %s\033[0m\n' "$*"; }
ok()   { printf '   \033[32mok\033[0m %s\n' "$*"; }
warn() { printf '   \033[33m!\033[0m %s\n' "$*"; }

addon_step() {     # copy the addon into every WoW game folder found (_forever_, _retail_, ...)
  local found=0 wow target old sv
  while IFS= read -r wow; do
    [ -d "$wow" ] || continue
    mkdir -p "$wow/Interface/AddOns"
    target="$wow/Interface/AddOns/MySteamDeckGetsMe"
    old="$wow/Interface/AddOns/WowVoice"          # the addon's name until v0.5.15
    if [ -d "$target" ] && [ ! -f "$target/.installed-by-app" ]; then
      ok "$(basename "$wow"): the addon is already there (from CurseForge?). The app keeps it up to date."
    else
      rm -rf "$target"
      cp -r "$DIR/addon/MySteamDeckGetsMe" "$target"
      touch "$target/.installed-by-app"          # ours: the uninstaller removes it
      ok "copied to $(basename "$wow") ($wow)"
      if [ -f "$old/.installed-by-app" ]; then    # ours under the old name: remove it, move its saved data
        rm -rf "$old"
        for sv in "$wow"/WTF/Account/*/SavedVariables/WowVoice.lua; do
          [ -f "$sv" ] && [ ! -f "${sv%WowVoice.lua}MySteamDeckGetsMe.lua" ] && cp "$sv" "${sv%WowVoice.lua}MySteamDeckGetsMe.lua"
        done
        ok "the old addon name (WowVoice) is replaced, your saved data moved along"
      fi
    fi
    found=1
  done < <(python3 "$DIR/service/wowfolders.py" 2>/dev/null || true)
  if [ "$found" != 1 ]; then
    warn "WoW was not found on this machine. Install it first (Battle.net through Steam or Lutris), then run this again."
    warn "Is it there, in an unusual place? Show it:  python3 $DIR/service/wowfolders.py set \"/the/folder/named/World of Warcraft\""
  fi
}
if [ "$ONLY_ADDON" = 1 ]; then
  step "The WoW addon"
  addon_step
  exit 0
fi

if [ "$SERVICE" = 1 ] && [ "$DIR" != "$HOME/my-steam-deck-gets-me" ]; then
  echo "Please put this folder at ~/my-steam-deck-gets-me (the autostart expects it there): it is at $DIR"
  exit 1
fi

step "1/5 Checking the system"
for tool in pw-record pactl pgrep curl; do
  command -v "$tool" >/dev/null && ok "$tool" || { warn "$tool is missing (SteamOS has it; other systems: install it)"; exit 1; }
done
command -v xdotool >/dev/null && ok "xdotool (Desktop Mode window check)" || warn "xdotool missing: in Desktop Mode the tool can't see which window is in front"
[ -w /dev/uinput ] && ok "/dev/uinput (typing into WoW)" || warn "/dev/uinput is not writable: the tool can't type (SteamOS allows it for the deck user)"

step "2/5 Python and packages"
mkdir -p "$DIR/tools/bin"
if [ ! -x "$DIR/tools/bin/uv" ]; then
  curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR="$DIR/tools/bin" INSTALLER_NO_MODIFY_PATH=1 sh >/dev/null
fi
ok "uv $("$DIR/tools/bin/uv" --version | cut -d' ' -f2)"
# shellcheck source=env.sh
source "$DIR/env.sh"
[ -x "$DIR/envs/sherpa/bin/python" ] || uv venv -q --python 3.12 "$DIR/envs/sherpa"
uv pip install -q --python "$DIR/envs/sherpa/bin/python" -r "$DIR/envs/requirements-tool.txt"
"$DIR/envs/sherpa/bin/python" -c "import transcribe_cpp, sherpa_onnx, soxr, soundfile, numpy, dbus_next" && ok "packages"

step "3/5 Speech model (about 1.2 GB) and pause detector"
fetch() {   # url target min_bytes
  if [ -f "$2" ] && [ "$(stat -c %s "$2")" -ge "$3" ]; then ok "$(basename "$2") (already there)"; return; fi
  mkdir -p "$(dirname "$2")"
  curl -L --fail --progress-bar -o "$2.part" "$1" && mv "$2.part" "$2"
  [ "$(stat -c %s "$2")" -ge "$3" ] && ok "$(basename "$2")" || { warn "$(basename "$2") looks incomplete"; exit 1; }
}
fetch https://huggingface.co/handy-computer/parakeet-unified-en-0.6b-gguf/resolve/main/parakeet-unified-en-0.6b-F16.gguf \
  "$DIR/models/gguf/handy-computer--parakeet-unified-en-0.6b-gguf/parakeet-unified-en-0.6b-F16.gguf" 1000000000
fetch https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/silero_vad.onnx \
  "$DIR/models/silero_vad.onnx" 500000

step "4/5 The WoW addon"
if [ "$ADDON" = 0 ]; then
  ok "skipped (--no-addon): get it with CurseForge, https://www.curseforge.com/wow/addons/my-steam-deck-gets-me"
else
  addon_step
fi

step "5/5 Autostart, the menu-bar icon and your talk button"
PY="$DIR/envs/sherpa/bin/python"
BUTTON="${BUTTON:-$("$PY" "$DIR/service/talkbutton.py" get)}"   # R4, or what was chosen before
"$PY" "$DIR/service/talkbutton.py" set "$BUTTON"      # for the app, and for the hints the addon shows
ok "hold $BUTTON to talk (change it in the game: press it twice > Options > Talk button)"
if [ "$SERVICE" = 0 ]; then
  ok "autostart and menu-bar icon skipped (--no-service)"
else
  mkdir -p "$HOME/.config/systemd/user" "$DIR/.cache"
  cp "$DIR/service/my-steam-deck-gets-me.service" "$HOME/.config/systemd/user/my-steam-deck-gets-me.service"
  systemctl --user daemon-reload
  systemctl --user enable -q my-steam-deck-gets-me
  systemctl --user restart my-steam-deck-gets-me
  sleep 1
  systemctl --user is-active -q my-steam-deck-gets-me && ok "running; it sleeps until you start Battle.net or WoW" \
    || { warn "the service didn't start: systemctl --user status my-steam-deck-gets-me"; exit 1; }
  ok "menu-bar icon: $("$PY" "$DIR/service/desktop.py" install)"
fi
busy="$("$PY" "$DIR/service/talkbutton.py" steam "$BUTTON" 2>/dev/null || true)"

line() { printf '\033[1;36m%s\033[0m\n' "  ─────────────────────────────────────────────────────────────"; }
echo; line
printf '\033[1;32m  All done!\033[0m\n\n'
echo '  1. Start Battle.net and WoW. "Voice ready" appears shortly after you enter the world.'
echo "  2. Hold $BUTTON, speak, let go. Press $BUTTON twice to choose who hears you."
echo "  3. Another talk button? Press $BUTTON twice > Options > Talk button."
[ "$SERVICE" = 1 ] && echo "  The icon in the desktop's menu bar pauses, restarts or quits the app."
if [ -n "$busy" ]; then
  echo
  warn "$busy"
  echo "     Both happen while you talk. Pick another talk button in the game, or clear $BUTTON in Steam:"
  echo "     your WoW / Battle.net entry > Controller settings > Edit layout > Back grip buttons."
fi
echo
echo '  Uninstall:  the menu-bar icon > Uninstall, or  bash ~/my-steam-deck-gets-me/uninstall.sh'
line
