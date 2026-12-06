#!/usr/bin/env bash
# Create/refresh .venv with the scanner (editable) + dev tools. Never touches system Python packages.
#   ./setup.sh [--recreate] [--no-dev]
set -euo pipefail
cd "$(dirname "$0")"
PY="${PYTHON:-python3.14}"
command -v "$PY" >/dev/null || PY=python3
extras='[dev]'
for a in "$@"; do
  case "$a" in
    --recreate) rm -rf .venv ;;
    --no-dev) extras='' ;;
    *) echo "unknown option: $a" >&2; exit 2 ;;
  esac
done
[[ -x .venv/bin/python ]] || "$PY" -m venv .venv
.venv/bin/python -m pip install -q --upgrade pip
.venv/bin/python -m pip install -q -e ".$extras"
echo "msc_scanner env ready: ./mysummercar_scanner.sh"
