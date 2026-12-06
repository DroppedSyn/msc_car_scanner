#!/usr/bin/env bash
# Create/refresh .venv with the scanner (editable) + dev tools. Never touches system Python packages.
#   ./setup.sh [--recreate] [--no-dev] [--desktop | --uninstall-desktop]
#   --desktop adds "My Summer Car scanner" (with its icon) to your application menu.
set -euo pipefail
cd "$(dirname "$0")"
PY="${PYTHON:-python3.14}"
command -v "$PY" >/dev/null || PY=python3
extras='[dev]'
apps="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
entry="$apps/msc-scanner.desktop"
for a in "$@"; do
  case "$a" in
    --recreate) rm -rf .venv ;;
    --no-dev) extras='' ;;
    --uninstall-desktop) rm -f "$entry"; echo "removed $entry"; exit 0 ;;
    --desktop)
      mkdir -p "$apps"
      cat > "$entry" <<DESKTOP
[Desktop Entry]
Type=Application
Name=My Summer Car scanner
Comment=Read-only OBD2-style scanner for My Summer Car saves
Exec=$PWD/mysummercar_scanner.sh
Icon=$PWD/src/msc_scanner/assets/icon.svg
Terminal=false
Categories=Game;Utility;
StartupWMClass=msc_scanner
DESKTOP
      echo "added $entry"
      ;;
    *) echo "unknown option: $a" >&2; exit 2 ;;
  esac
done
[[ -x .venv/bin/python ]] || "$PY" -m venv .venv
.venv/bin/python -m pip install -q --upgrade pip
.venv/bin/python -m pip install -q -e ".$extras"
echo "msc_scanner env ready: ./mysummercar_scanner.sh"
