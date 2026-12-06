#!/usr/bin/env bash
# Launch the My Summer Car save scanner (GUI with no args; --report / --json for text output).
set -euo pipefail
here="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
if [[ ! -x "$here/.venv/bin/python" ]]; then
  echo "No virtual environment yet. Run: $here/setup.sh" >&2
  exit 1
fi
exec "$here/.venv/bin/python" -m msc_scanner "$@"
