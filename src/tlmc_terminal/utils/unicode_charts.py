"""Rich Unicode visualizations: LifecycleFunnelBar and Braille QuotaSnapshotsChart."""

from __future__ import annotations

from collections.abc import Mapping

from rich.text import Text

LIFECYCLE_ORDER: tuple[tuple[str, str], ...] = (
    ("available", "#34d399"),
    ("in_progress", "#38bdf8"),
    ("ready_to_submit", "#6ee7b7"),
    ("submitted", "#0ea5e9"),
    ("merged", "#10b981"),
    ("pr_closed", "#fbbf24"),
    ("resubmit_exhausted", "#f87171"),
    ("unprovable", "#a1a1aa"),
    ("solved_upstream", "#71717a"),
)

_SERIES_COLORS: tuple[str, ...] = ("#38bdf8", "#34d399", "#fbbf24", "#c084fc", "#f87171")
_BRAILLE_BITS: tuple[tuple[int, int], ...] = (
    (0x01, 0x08),
    (0x02, 0x10),
    (0x04, 0x20),
    (0x40, 0x80),
)


def render_funnel_segments(counts: Mapping[str, int], width: int = 60) -> list[tuple[str, int, int, str]]:
    """Compute proportional bar widths returning [(status, count, cells, color_hex), ...]."""
    total = sum(max(0, int(v)) for v in counts.values())
    if total <= 0 or width <= 0:
        return []
    ordered: list[tuple[str, int, str]] = []
    seen: set[str] = set()
    for status, color in LIFECYCLE_ORDER:
        val = int(counts.get(status, 0))
        if val > 0:
            ordered.append((status, val, color))
            seen.add(status)
    for status, raw_val in counts.items():
        val = int(raw_val)
        if status not in seen and val > 0:
            ordered.append((status, val, "#a1a1aa"))

    result: list[tuple[str, int, int, str]] = []
    remaining = width
    for idx, (status, val, color) in enumerate(ordered):
        if idx == len(ordered) - 1:
            cells = max(1, remaining)
        else:
            cells = max(1, round((val / total) * width))
            cells = min(cells, max(1, remaining - (len(ordered) - idx - 1)))
        remaining -= cells
        result.append((status, val, cells, color))
    return result


def render_braille_timeseries(
    series: Mapping[str, list[float]],
    *,
    width: int = 44,
    height_rows: int = 5,
) -> Text:
    """Render multi-series 0.0..1.0 quota percentage history using Unicode Braille characters."""
    out = Text()
    non_empty = [(name, [max(0.0, min(1.0, float(v))) for v in vals]) for name, vals in series.items() if vals]
    if not non_empty:
        out.append("No quota snapshots available.", style="dim")
        return out

    px_w = max(8, width * 2)
    px_h = max(4, height_rows * 4)
    grid: list[list[int]] = [[0 for _ in range(width)] for _ in range(height_rows)]
    cell_color: list[list[str | None]] = [[None for _ in range(width)] for _ in range(height_rows)]

    for s_idx, (_, values) in enumerate(non_empty):
        color = _SERIES_COLORS[s_idx % len(_SERIES_COLORS)]
        n = len(values)
        for x in range(px_w):
            pos = 0.0 if n == 1 else (x / (px_w - 1)) * (n - 1)
            lo = int(pos)
            hi = min(n - 1, lo + 1)
            frac = pos - lo
            val = values[lo] * (1.0 - frac) + values[hi] * frac
            py = int(round((1.0 - val) * (px_h - 1)))
            cy, ry = divmod(py, 4)
            cx, rx = divmod(x, 2)
            grid[cy][cx] |= _BRAILLE_BITS[ry][rx]
            cell_color[cy][cx] = color

    for r in range(height_rows):
        pct_label = f"{int(round((1.0 - r / max(1, height_rows - 1)) * 100)):3d}% │ "
        out.append(pct_label, style="dim")
        for c in range(width):
            ch = chr(0x2800 | grid[r][c])
            out.append(ch, style=cell_color[r][c] or "#3f3f46")
        out.append("\n")

    out.append("     └" + "─" * width + "\n", style="dim")
    for s_idx, (name, values) in enumerate(non_empty):
        color = _SERIES_COLORS[s_idx % len(_SERIES_COLORS)]
        latest = int(round(values[-1] * 100))
        out.append("● ", style=color)
        out.append(f"{name}: {latest}%   ", style="bold")
    return out
