"""Entry point: no args → GUI; --report / --json / --print-baseline → text output.

Exit 0, or 1 if no save was found.
"""

import argparse
import sys
from pathlib import Path

from msc_scanner import __version__
from msc_scanner.baseline import baseline_toml, default_path, load_baseline
from msc_scanner.report import json_report, text_report
from msc_scanner.rules import scan
from msc_scanner.save import load_save
from msc_scanner.steam import find_save_dir


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="mysummercar_scanner",
        description="Read-only 'OBD2 scanner' for My Summer Car saves. Never changes the save.",
    )
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    p.add_argument("--save-dir", type=Path, help="scan this folder instead of finding it via Steam")
    p.add_argument("--report", action="store_true", help="print a text report instead of the GUI")
    p.add_argument("-v", "--verbose", action="store_true", help="with --report: show evidence")
    p.add_argument("--json", action="store_true", help="print the findings as JSON")
    p.add_argument(
        "--baseline",
        type=Path,
        help=f"tuning baseline file to compare against (default: {default_path()})",
    )
    p.add_argument(
        "--compare",
        type=Path,
        metavar="DIR",
        help="also compare with an earlier save in DIR (wear since then, coolant loss)",
    )
    p.add_argument(
        "--print-baseline",
        action="store_true",
        help="print a tuning baseline made from the save's current settings (redirect it into "
        "the baseline file)",
    )
    a = p.parse_args(argv)
    if not (a.report or a.json or a.print_baseline):
        from msc_scanner.ui.app import run_gui  # Qt only when needed

        return run_gui(a.save_dir)
    folder = a.save_dir or find_save_dir()
    if folder is None or not folder.is_dir():
        print("My Summer Car save folder not found. Use --save-dir.", file=sys.stderr)
        return 1
    s = load_save(folder)
    if not s.is_save:
        print(f"No My Summer Car save files in {folder}.", file=sys.stderr)
        return 1
    if a.print_baseline:
        print(baseline_toml(s), end="")
        return 0
    baseline = load_baseline(a.baseline)
    previous = None
    if a.compare is not None:
        previous = load_save(a.compare)
        if not previous.is_save:
            print(f"No My Summer Car save files in {a.compare}.", file=sys.stderr)
            return 1
    findings = scan(s, baseline, previous)
    if a.json:
        print(json_report(s, findings), end="")
    else:
        print(
            text_report(s, findings, verbose=a.verbose, baseline=baseline, previous=previous),
            end="",
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
