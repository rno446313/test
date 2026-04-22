"""Terminal rendering: ANSI colors and Unicode box-drawn tables.

Everything here is UTF-8 and falls back gracefully when stdout is not a
tty (colors are stripped automatically).
"""
from __future__ import annotations

import os
import shutil
import sys
import unicodedata
from datetime import datetime, timezone
from typing import Iterable, Sequence

from .models import Priority, Status, Task


class Ansi:
    RESET = "\x1b[0m"
    BOLD = "\x1b[1m"
    DIM = "\x1b[2m"
    ITALIC = "\x1b[3m"
    STRIKE = "\x1b[9m"

    # 256-color palette picks; chosen to be readable on both light/dark.
    RED = "\x1b[38;5;203m"
    GREEN = "\x1b[38;5;114m"
    YELLOW = "\x1b[38;5;221m"
    BLUE = "\x1b[38;5;75m"
    MAGENTA = "\x1b[38;5;176m"
    CYAN = "\x1b[38;5;80m"
    GREY = "\x1b[38;5;244m"


def _color_supported(stream) -> bool:
    if os.environ.get("NO_COLOR"):
        return False
    if os.environ.get("FORCE_COLOR"):
        return True
    return bool(stream.isatty())


def style(text: str, *codes: str, stream=sys.stdout) -> str:
    """Wrap text with ANSI codes, or return it unchanged when color is off."""
    if not codes or not _color_supported(stream):
        return text
    return "".join(codes) + text + Ansi.RESET


# --- width-aware text ----------------------------------------------------


def _char_width(ch: str) -> int:
    if unicodedata.east_asian_width(ch) in ("W", "F"):
        return 2
    if unicodedata.category(ch).startswith("M"):
        return 0
    return 1


def display_width(text: str) -> int:
    """Monospace display width, treating CJK/emoji as double-width."""
    return sum(_char_width(c) for c in text)


def _strip_ansi(text: str) -> str:
    out = []
    i = 0
    while i < len(text):
        if text[i] == "\x1b" and i + 1 < len(text) and text[i + 1] == "[":
            j = text.find("m", i)
            if j == -1:
                break
            i = j + 1
            continue
        out.append(text[i])
        i += 1
    return "".join(out)


def pad(text: str, width: int) -> str:
    visible = display_width(_strip_ansi(text))
    if visible >= width:
        return text
    return text + " " * (width - visible)


# --- table ---------------------------------------------------------------


def render_table(
    headers: Sequence[str],
    rows: Sequence[Sequence[str]],
    *,
    stream=sys.stdout,
) -> str:
    """Render rows as a Unicode box-drawn table."""
    cols = len(headers)
    widths = [display_width(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row[:cols]):
            widths[i] = max(widths[i], display_width(_strip_ansi(cell)))

    def line(left: str, sep: str, right: str, fill: str = "─") -> str:
        return left + sep.join(fill * (w + 2) for w in widths) + right

    def row_line(cells: Sequence[str]) -> str:
        parts = [" " + pad(c, widths[i]) + " " for i, c in enumerate(cells[:cols])]
        return "│" + "│".join(parts) + "│"

    styled_headers = [style(h, Ansi.BOLD, stream=stream) for h in headers]
    out = [
        line("┌", "┬", "┐"),
        row_line(styled_headers),
        line("├", "┼", "┤"),
        *[row_line(r) for r in rows],
        line("└", "┴", "┘"),
    ]
    return "\n".join(out)


# --- task-specific -------------------------------------------------------


_PRIO_COLORS = {
    Priority.LOW: Ansi.GREY,
    Priority.NORMAL: Ansi.BLUE,
    Priority.HIGH: Ansi.YELLOW,
    Priority.URGENT: Ansi.RED,
}

_PRIO_LABELS = {
    Priority.LOW: "low",
    Priority.NORMAL: "med",
    Priority.HIGH: "high",
    Priority.URGENT: "URG",
}


def format_due(dt: datetime | None, now: datetime | None = None) -> str:
    if dt is None:
        return ""
    now = now or datetime.now(timezone.utc)
    total = int((dt - now).total_seconds())
    if total == 0:
        return "now"
    # Truncate toward zero so "-1 hour ago" doesn't round down to "-1 day".
    sign = -1 if total < 0 else 1
    abs_total = abs(total)
    if abs_total < 3600:
        mins = max(1, abs_total // 60)
        return f"{sign * mins:+d}m"
    if abs_total < 86400:
        hours = abs_total // 3600
        return f"{sign * hours:+d}h"
    if abs_total < 86400 * 30:
        days = abs_total // 86400
        return f"{sign * days:+d}d"
    return dt.strftime("%Y-%m-%d")


def render_tasks(tasks: Iterable[Task], *, stream=sys.stdout) -> str:
    now = datetime.now(timezone.utc)
    rows: list[list[str]] = []
    for t in tasks:
        id_cell = style(f"#{t.id}", Ansi.DIM, stream=stream)
        prio_cell = style(_PRIO_LABELS[t.priority], _PRIO_COLORS[t.priority], stream=stream)

        title = t.title
        if t.status == Status.DONE:
            title = style(title, Ansi.STRIKE, Ansi.GREY, stream=stream)
        elif t.is_overdue:
            title = style(title, Ansi.RED, stream=stream)

        due_text = format_due(t.due_at, now=now)
        if t.is_overdue:
            due_cell = style(due_text, Ansi.RED, Ansi.BOLD, stream=stream)
        elif due_text:
            due_cell = style(due_text, Ansi.CYAN, stream=stream)
        else:
            due_cell = ""

        tag_cell = style(" ".join(f"#{tag}" for tag in t.tags), Ansi.MAGENTA, stream=stream)
        status_cell = {
            Status.OPEN: style("·", Ansi.GREEN, stream=stream),
            Status.DONE: style("✓", Ansi.GREEN, stream=stream),
            Status.CANCELLED: style("✗", Ansi.GREY, stream=stream),
        }.get(t.status, "?")

        rows.append([status_cell, id_cell, prio_cell, title, due_cell, tag_cell])

    if not rows:
        return style("no tasks", Ansi.DIM, stream=stream)

    return render_table(
        ["", "id", "prio", "title", "due", "tags"],
        rows,
        stream=stream,
    )


def term_width(default: int = 80) -> int:
    try:
        return shutil.get_terminal_size((default, 20)).columns
    except OSError:
        return default
