"""Shared pure formatting and safe DOM identifier utilities aligned with Web Dashboard."""

from __future__ import annotations

import re
import time
from datetime import UTC, datetime

_UNSAFE_DOM_RE = re.compile(r"[^A-Za-z0-9_-]")


def safe_dom_id(prefix: str, raw: str) -> str:
    """Build a valid Textual DOM id by replacing unsafe characters (e.g. '.', '/') with '__'."""
    cleaned = _UNSAFE_DOM_RE.sub("__", str(raw))
    return f"{prefix}{cleaned}"


def parse_iso_timestamp(iso_str: str | None) -> float | None:
    """Parse an ISO-8601 timestamp (or epoch seconds/ms) to POSIX UTC seconds."""
    if iso_str is None:
        return None
    if isinstance(iso_str, (int, float)):
        val = float(iso_str)
        return val / 1000.0 if val > 1e12 else val
    s = str(iso_str).strip()
    if not s:
        return None
    try:
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        return dt.timestamp()
    except ValueError:
        try:
            val = float(s)
            return val / 1000.0 if val > 1e12 else val
        except ValueError:
            return None


def format_utc_timestamp(ts_val: str | int | float | None) -> str:
    """Format an ISO string or epoch timestamp as concise UTC 'YYYY-MM-DD HH:MM:SSZ'."""
    ts = parse_iso_timestamp(ts_val)  # type: ignore[arg-type]
    if ts is None:
        return "—"
    return datetime.fromtimestamp(ts, tz=UTC).strftime("%Y-%m-%d %H:%M:%SZ")


def format_relative_time(iso_str: str | None, now_ts: float | None = None) -> str:
    """Format an ISO timestamp as a compact relative time ('12s ago', '5m ago', '3h ago', '2d ago')."""
    ts = parse_iso_timestamp(iso_str)
    if ts is None:
        return "—"
    now = time.time() if now_ts is None else now_ts
    diff = max(0, int(now - ts))
    if diff < 60:
        return f"{diff}s ago"
    mins = diff // 60
    if mins < 60:
        return f"{mins}m ago"
    hrs = mins // 60
    if hrs < 24:
        return f"{hrs}h ago"
    days = hrs // 24
    return f"{days}d ago"


def format_reset_countdown(iso_str: str | None, now_ts: float | None = None) -> str:
    """Format a future reset timestamp as 'now', 'in Xm', 'in Xh Ym', or 'in Xd Yh'."""
    ts = parse_iso_timestamp(iso_str)
    if ts is None:
        return ""
    now = time.time() if now_ts is None else now_ts
    rem = int(ts - now)
    if rem <= 0:
        return "now"
    if rem < 60:
        return f"in {rem}s"
    mins = rem // 60
    if mins < 60:
        return f"in {mins}m"
    hrs, rem_m = divmod(mins, 60)
    if hrs < 24:
        return f"in {hrs}h {rem_m}m" if rem_m else f"in {hrs}h"
    days, rem_h = divmod(hrs, 24)
    return f"in {days}d {rem_h}h" if rem_h else f"in {days}d"


def format_duration(
    started_at: str | None,
    ended_at: str | None = None,
    now_ts: float | None = None,
) -> str:
    """Format elapsed duration between started_at and ended_at (or now if running)."""
    start_ts = parse_iso_timestamp(started_at)
    if start_ts is None:
        return "—"
    end_ts = parse_iso_timestamp(ended_at)
    if end_ts is None:
        end_ts = time.time() if now_ts is None else now_ts
    sec = max(0, int(end_ts - start_ts))
    if sec < 60:
        return f"{sec}s"
    mins, rem_s = divmod(sec, 60)
    if mins < 60:
        return f"{mins}m {rem_s}s" if rem_s else f"{mins}m"
    hrs, rem_m = divmod(mins, 60)
    return f"{hrs}h {rem_m}m" if rem_m else f"{hrs}h"


def format_byte_size(size_bytes: int | None) -> str:
    """Format a byte count as B / KB / MB."""
    if size_bytes is None:
        return "—"
    n = max(0, int(size_bytes))
    if n < 1024:
        return f"{n} B"
    if n < 1024 * 1024:
        return f"{n / 1024:.1f} KB"
    return f"{n / (1024 * 1024):.2f} MB"


def format_compact_tokens(n: int | None) -> str:
    """Format token counts compactly ('—', '850', '12.5k', '1.50M')."""
    if n is None:
        return "—"
    val = int(n)
    if abs(val) >= 1_000_000:
        return f"{val / 1_000_000:.2f}M"
    if abs(val) >= 1_000:
        return f"{val / 1_000:.1f}k" if val % 1000 != 0 else f"{val // 1000}k"
    return str(val)


def to_remaining_fraction(val: float | int | None) -> float:
    """Normalize a quota remaining value in 0..1 or 0..100 to a clamped 0.0..1.0 fraction."""
    if val is None:
        return 0.0
    f = float(val)
    if f > 1.0:
        f = f / 100.0
    return max(0.0, min(1.0, f))


def render_progress_bar(fraction: float, width: int = 8) -> str:
    """Render a compact Unicode block bar ('▰▰▰▰▱▱▱▱')."""
    clamped = max(0.0, min(1.0, float(fraction)))
    filled = int(round(clamped * width))
    return "▰" * filled + "▱" * max(0, width - filled)
