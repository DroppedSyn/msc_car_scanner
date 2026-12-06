"""Plain-text and JSON scan reports (for the CLI and for pasting into a chat)."""

import json
from dataclasses import asdict

from msc_scanner import __version__
from msc_scanner.baseline import Baseline
from msc_scanner.electrical import circuits
from msc_scanner.rules import SYSTEMS, Finding, Severity, scan, system_status
from msc_scanner.save import SaveData

MARK = {Severity.FAULT: "✖", Severity.WARNING: "▲", Severity.CHECK: "?", Severity.INFO: "·"}


def summary_line(s: SaveData, findings: list[Finding]) -> str:
    counts = {sev: sum(f.severity == sev for f in findings) for sev in Severity}
    days = s.number("StatsDaysPassed")
    money = s.number("PlayerMoney")
    bits = [
        f"{counts[Severity.FAULT]} faults",
        f"{counts[Severity.WARNING]} warnings",
        f"{counts[Severity.CHECK]} checks",
    ]
    if days is not None:
        bits.append(f"day {days:.0f}")
    if money is not None:
        bits.append(f"{money:,.2f} mk")
    return " · ".join(bits)


def text_report(
    s: SaveData,
    findings: list[Finding] | None = None,
    verbose: bool = False,
    baseline: Baseline | None = None,
    previous: SaveData | None = None,
) -> str:
    findings = scan(s, baseline, previous) if findings is None else findings
    lines = [f"My Summer Car scanner {__version__} · {s.folder}"]
    if baseline is not None and baseline.path is not None:
        lines.append(f"Tuning baseline: {baseline.path}")
    if previous is not None:
        when = max(previous.modified.values(), default=None)
        stamp = f" (saved {when:%Y-%m-%d %H:%M})" if when else ""
        lines.append(f"Compared with: {previous.folder}{stamp}")
    if s.missing:
        lines.append(f"Missing save files: {', '.join(s.missing)}")
    lines.append(summary_line(s, findings))
    lines.append("")
    status = system_status(findings)
    lines.append(
        "  ".join(f"{name}: {status[name].label if status[name] else 'OK'}" for name in SYSTEMS)
    )
    if not s.partial:
        lines.append("")
        lines.append("Electrical circuits:")
        for c in circuits(s):
            lines.append(f"  {c.name}: {c.verdict}")
            if verbose:
                lines.extend(
                    f"      {lk.label}: {lk.status.value} ({lk.detail})"
                    for lk in c.links
                    if lk.status.is_problem
                )
    for f in findings:
        lines.append("")
        lines.append(f"{MARK[f.severity]} {f.code} [{f.system}] {f.title}  ({f.confidence})")
        if f.detail:
            lines.append(f"    {f.detail}")
        if verbose:
            lines.extend(f"      {k} = {v}" for k, v in f.evidence)
    return "\n".join(lines) + "\n"


def json_report(s: SaveData, findings: list[Finding] | None = None) -> str:
    findings = scan(s) if findings is None else findings
    data = {
        "version": __version__,
        "folder": str(s.folder),
        "missing": s.missing,
        "findings": [
            {**asdict(f), "severity": f.severity.name.lower(), "evidence": dict(f.evidence)}
            for f in findings
        ],
    }
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"
