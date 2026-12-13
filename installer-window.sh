#!/bin/bash
# My Steam Deck Gets Me: starts the installer's window (installer-window.py: one window with the steps, their
# check marks and a Next button). Started by "Install-My-Steam-Deck-Gets-Me.desktop", or:
#   bash ~/my-steam-deck-gets-me/installer-window.sh
# Without a desktop (no display, or a Python without tkinter) it runs install.sh in the terminal instead.
set -uo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ] && python3 -c "import tkinter" 2>/dev/null; then
  exec python3 "$DIR/installer-window.py" "$@"
fi
exec bash "$DIR/install.sh" "$@"
