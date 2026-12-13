#!/bin/bash
# My Steam Deck Gets Me: uninstaller. Stops the autostart and removes the addon.
#   bash uninstall.sh            in a terminal: your ~/my-steam-deck-gets-me folder (with your names list and dictation
#                                history) is only deleted when you confirm
#   bash uninstall.sh --window   what "Uninstall" in the menu-bar icon runs: one "are you sure?" window, then it
#                                removes everything, the folder too, and says so in a last window
set -uo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TITLE="My Steam Deck Gets Me"
WINDOW=0; [ "${1:-}" = "--window" ] && WINDOW=1
if [ ! -f "$DIR/service/sleeper.py" ]; then
  echo "$DIR is not an installed copy of the app: nothing done" >&2; exit 1
fi

if [ "$WINDOW" = 1 ]; then
  if ! command -v kdialog >/dev/null; then
    echo "no kdialog here: run  bash $DIR/uninstall.sh  in a terminal instead" >&2; exit 1
  fi
  ICON="$(mktemp --suffix=.png)"; trap 'rm -f "$ICON"' EXIT          # (the folder with the picture goes too)
  cp "$DIR/service/icons/app-128.png" "$ICON" 2>/dev/null
  kdialog --title "$TITLE" --icon "$ICON" --yes-label "Remove everything" --no-label "Keep it" --warningyesno \
"Remove $TITLE from this Deck?

This removes:
  •  the app, its autostart and its menu-bar icon
  •  the folder $DIR: the speech model, your settings, your names list and your saved dictations
  •  its addon in World of Warcraft

This can't be undone. To use it again, you need to run the installer again." || exit 0
fi

remove() {
  systemctl --user disable --now my-steam-deck-gets-me 2>/dev/null
  rm -f "$HOME/.config/systemd/user/my-steam-deck-gets-me.service"
  systemctl --user daemon-reload
  echo "autostart removed"
  echo "menu-bar icon and app-menu entry: $(python3 "$DIR/service/desktop.py" uninstall)"
  python3 "$DIR/service/gamesound.py" --reset    # WoW's volume back to normal, should the app have left it down
  while IFS= read -r wow; do                       # wherever WoW is (service/wowfolders.py)
    for name in MySteamDeckGetsMe WowVoice; do
      addon="$wow/Interface/AddOns/$name"
      [ -d "$addon" ] || continue
      if [ -f "$addon/.installed-by-app" ]; then
        rm -rf "$addon" && echo "addon removed from $(basename "$wow")"
      else
        echo "the addon in $(basename "$wow") came from CurseForge: remove it there (CurseForge would still list it otherwise)"
      fi
    done
  done < <(python3 "$DIR/service/wowfolders.py" 2>/dev/null || true)
}

if [ "$WINDOW" = 1 ]; then
  REPORT="$(remove 2>&1)"
  cd / && rm -rf "$DIR"
  NOTE=""
  case "$REPORT" in *"came from CurseForge"*)
    NOTE="

The addon in World of Warcraft came from CurseForge and is still there: remove it in CurseForge." ;;
  esac
  if [ -e "$DIR" ]; then
    kdialog --title "$TITLE" --icon "$ICON" --sorry "The app is switched off, but the folder $DIR could not be deleted. Delete it by hand.$NOTE"
    exit 1
  fi
  kdialog --title "$TITLE" --icon "$ICON" --msgbox "$TITLE is removed from this Deck.$NOTE

To use it again, run the installer again."
  exit 0
fi

remove
if [ -d "$DIR/backups" ] && [ -t 0 ]; then
  read -r -p "Put your original Steam controller layout back? Steam must be closed. [y/N] " answer
  if [ "$answer" = "y" ] || [ "$answer" = "Y" ]; then
    bash "$DIR/restore-controller-layout.sh"
  fi
fi
read -r -p "Also delete $DIR (models, settings, your dictation history)? [y/N] " answer
if [ "$answer" = "y" ] || [ "$answer" = "Y" ]; then
  cd / && rm -rf "$DIR" && echo "deleted $DIR"
else
  echo "kept $DIR"
fi
