"""Productivity statistics: counts, streaks, and a GitHub-style heatmap."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Iterable

from .models import Status, Task
from .render import Ansi, style


@dataclass
class Stats:
    total_open: int
    total_done: int
    completed_last_7_days: int
    completed_last_30_days: int
    current_streak_days: int
    longest_streak_days: int
    by_day: dict[date, int]


def _completed_on(task: Task) -> date | None:
    if task.status != Status.DONE or task.completed_at is None:
        return None
    dt = task.completed_at
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone().date()


def compute_stats(tasks: Iterable[Task], *, today: date | None = None) -> Stats:
    today = today or datetime.now().astimezone().date()
    by_day: Counter[date] = Counter()
    total_open = 0
    total_done = 0
    for t in tasks:
        if t.status == Status.OPEN:
            total_open += 1
        if t.status == Status.DONE:
            total_done += 1
            d = _completed_on(t)
            if d is not None:
                by_day[d] += 1

    last7 = sum(n for d, n in by_day.items() if (today - d).days < 7 and d <= today)
    last30 = sum(n for d, n in by_day.items() if (today - d).days < 30 and d <= today)
    current, longest = _streaks(by_day, today)
    return Stats(
        total_open=total_open,
        total_done=total_done,
        completed_last_7_days=last7,
        completed_last_30_days=last30,
        current_streak_days=current,
        longest_streak_days=longest,
        by_day=dict(by_day),
    )


def _streaks(by_day: dict[date, int], today: date) -> tuple[int, int]:
    if not by_day:
        return 0, 0
    days = sorted(by_day.keys())
    longest = 1
    run = 1
    for prev, cur in zip(days, days[1:]):
        if (cur - prev).days == 1:
            run += 1
            longest = max(longest, run)
        else:
            run = 1
    # current streak: walk back from today
    current = 0
    cursor = today
    while cursor in by_day:
        current += 1
        cursor -= timedelta(days=1)
    return current, longest


# --- heatmap rendering ---------------------------------------------------

# Braille-free 5-level shades using Unicode blocks.
_SHADES = [" ", "░", "▒", "▓", "█"]
_SHADE_COLORS = [
    Ansi.GREY,
    "\x1b[38;5;22m",   # dark green
    "\x1b[38;5;28m",
    "\x1b[38;5;34m",
    "\x1b[38;5;40m",   # bright green
]


def _level(count: int, *, peak: int) -> int:
    if count <= 0:
        return 0
    if peak <= 1:
        return min(4, count)
    # buckets: 0, 1, 2, 3, 4 (mapped from ratio)
    ratio = count / peak
    if ratio >= 0.75:
        return 4
    if ratio >= 0.50:
        return 3
    if ratio >= 0.25:
        return 2
    return 1


def render_heatmap(
    by_day: dict[date, int],
    *,
    weeks: int = 26,
    today: date | None = None,
    stream=None,
) -> str:
    """Render a Mon..Sun x N-weeks heatmap (most recent week on the right).

    Each cell is a colored block, 5 intensity levels. Month labels float
    above the week columns where the month changes.
    """
    import sys
    stream = stream or sys.stdout
    today = today or datetime.now().astimezone().date()

    # Align columns to ISO weeks: each column starts on Monday.
    end = today
    start = end - timedelta(days=end.weekday()) - timedelta(weeks=weeks - 1)

    peak = max(by_day.values()) if by_day else 0

    # Build a 7-row x weeks-col matrix of counts.
    grid: list[list[int]] = [[0] * weeks for _ in range(7)]
    for w in range(weeks):
        week_start = start + timedelta(weeks=w)
        for dow in range(7):
            d = week_start + timedelta(days=dow)
            if d <= end:
                grid[dow][w] = by_day.get(d, 0)

    # Month header row: put abbreviation above the first Monday of each month.
    month_row = [" "] * weeks
    prev_month = None
    for w in range(weeks):
        d = start + timedelta(weeks=w)
        if d.month != prev_month:
            label = d.strftime("%b")
            # label is 3 chars; write into row over this column
            for i, ch in enumerate(label):
                if w + i < weeks:
                    month_row[w + i] = ch
            prev_month = d.month

    dow_labels = ["Mon", "   ", "Wed", "   ", "Fri", "   ", "   "]

    lines: list[str] = []
    lines.append("    " + "".join(month_row))
    for dow in range(7):
        cells = []
        for w in range(weeks):
            count = grid[dow][w]
            d = start + timedelta(weeks=w, days=dow)
            if d > end:
                cells.append(" ")
                continue
            lvl = _level(count, peak=peak)
            cells.append(style(_SHADES[lvl], _SHADE_COLORS[lvl], stream=stream))
        lines.append(f"{dow_labels[dow]} " + "".join(cells))

    legend = "  less " + "".join(
        style(s, c, stream=stream) for s, c in zip(_SHADES, _SHADE_COLORS)
    ) + " more"
    lines.append("")
    lines.append(legend)
    return "\n".join(lines)


def render_summary(stats: Stats, *, stream=None) -> str:
    import sys
    stream = stream or sys.stdout
    def n(label: str, value: int, color: str = Ansi.CYAN) -> str:
        return f"  {label:<20s} {style(str(value), color, Ansi.BOLD, stream=stream)}"
    return "\n".join([
        style("Productivity", Ansi.BOLD, stream=stream),
        n("open tasks", stats.total_open, Ansi.YELLOW),
        n("completed total", stats.total_done, Ansi.GREEN),
        n("done last 7 days", stats.completed_last_7_days, Ansi.GREEN),
        n("done last 30 days", stats.completed_last_30_days, Ansi.GREEN),
        n("current streak", stats.current_streak_days, Ansi.MAGENTA),
        n("longest streak", stats.longest_streak_days, Ansi.MAGENTA),
    ])
