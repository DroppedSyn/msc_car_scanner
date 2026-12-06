"""Pure display formatting: sizes, local times, relative times (no Qt)."""

from datetime import UTC, datetime, tzinfo

__all__ = [
    "human_size",
    "local_date",
    "local_time",
    "parse_iso",
    "relative",
    "short_time",
    "size_pair",
    "truncate",
]


def parse_iso(ts: str) -> datetime:
    """ISO-8601 (with Z or an offset) → tz-aware datetime."""
    dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError(f"timestamp without timezone: {ts!r}")
    return dt


def human_size(n: int) -> str:
    """Bytes as B / KiB / MiB / GiB / TiB with one decimal."""
    if n < 1024:
        return f"{n} B"
    value = float(n)
    for unit in ("KiB", "MiB", "GiB", "TiB"):
        value /= 1024
        if value < 1024 or unit == "TiB":
            return f"{value:.1f} {unit}"
    raise AssertionError("unreachable")


def size_pair(part: int, total: int) -> str:
    """'691.8 KiB of 1.7 MiB'."""
    return f"{human_size(part)} of {human_size(total)}"


def local_time(ts: str | None, tz: tzinfo | None = None) -> str:
    """ISO timestamp → '1 Nov 2026, 05:30' in local time ('' for None)."""
    if not ts:
        return ""
    dt = parse_iso(ts).astimezone(tz)
    return f"{dt.day} {dt:%b %Y}, {dt:%H:%M}"


def short_time(ts: str | None, tz: tzinfo | None = None) -> str:
    """ISO timestamp → '1 Nov, 05:30' in local time."""
    if not ts:
        return ""
    dt = parse_iso(ts).astimezone(tz)
    return f"{dt.day} {dt:%b}, {dt:%H:%M}"


def local_date(ts: str | None, tz: tzinfo | None = None) -> str:
    """ISO timestamp → '30 Dec 2026' in local time."""
    if not ts:
        return ""
    dt = parse_iso(ts).astimezone(tz)
    return f"{dt.day} {dt:%b %Y}"


def relative(ts: str, now: datetime | None = None) -> str:
    """'2 days ago' / 'in 3 hours' / 'just now'."""
    now = now or datetime.now(UTC)
    delta = (now - parse_iso(ts)).total_seconds()
    future = delta < 0
    secs = abs(int(delta))
    for size, unit in (
        (86400 * 365, "year"),
        (86400 * 30, "month"),
        (86400, "day"),
        (3600, "hour"),
        (60, "minute"),
    ):
        if secs >= size:
            n = secs // size
            text = f"{n} {unit}{'s' if n != 1 else ''}"
            return f"in {text}" if future else f"{text} ago"
    return "just now"


def truncate(text: str, width: int) -> str:
    """Collapse whitespace and shorten to width characters with an ellipsis."""
    text = " ".join(text.split())
    return text if len(text) <= width else text[: max(width - 1, 0)] + "…"
