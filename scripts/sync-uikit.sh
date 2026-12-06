#!/usr/bin/env bash
# Copy the uikit package and its tests from the uikit repo into the scanner (vendored copy).
#   scripts/sync-uikit.sh [path/to/uikit]      (default: ../uikit next to this repo)
# Refuses if the uikit repo has uncommitted changes, so the recorded commit is exact.
# Never touches anything outside src/uikit/ and tests/uikit/test_uikit_*.py.
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
src="$(cd "${1:-$here/../uikit}" && pwd)"
[[ -f "$src/src/uikit/__init__.py" ]] || { echo "not a uikit repo: $src" >&2; exit 1; }
if [[ -n "$(git -C "$src" status --porcelain)" ]]; then
  echo "uikit repo has uncommitted changes; commit them first: $src" >&2
  exit 1
fi
rsync -a --delete --exclude '__pycache__/' --exclude 'VENDORED' "$src/src/uikit/" "$here/src/uikit/"
rm -f "$here"/tests/uikit/test_uikit_*.py
cp "$src"/tests/test_uikit_*.py "$here/tests/uikit/"
commit="$(git -C "$src" rev-parse HEAD)"
desc="$(git -C "$src" describe --tags --always)"
cat > "$here/src/uikit/VENDORED" <<TXT
Vendored copy of uikit. Do not edit here: change the uikit repo, commit, then run
scripts/sync-uikit.sh from the scanner.
source: ../uikit
commit: $commit ($desc)
TXT
echo "synced uikit $desc into msc_scanner"
git -C "$here" status --short -- src/uikit tests/uikit
