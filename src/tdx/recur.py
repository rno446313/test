"""Recurrence rules.

The rule grammar is a tiny subset of RFC 5545 RRULE, enough for the
common cases without pulling in ``dateutil``::

    daily
    weekly
    monthly
    every 2 days
    every 3 weeks
    every mon,wed,fri          # weekly on specific days

The returned rule is an opaque string that round-trips through the DB.
``next_occurrence`` computes the next datetime strictly after the given
reference time.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Iterable

from .models import Task


_WEEKDAYS = {
    "mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6,
}


def normalize(rule: str) -> str:
    """Validate and canonicalise a user-entered rule.

    Raises :class:`ValueError` on malformed input.
    """
    raw = rule.strip().lower()
    if raw in {"daily", "weekly", "monthly"}:
        return raw

    m = re.fullmatch(r"every\s+(\d+)\s+(day|days|week|weeks|month|months)", raw)
    if m:
        n = int(m.group(1))
        if n < 1:
            raise ValueError("interval must be >= 1")
        unit = m.group(2).rstrip("s")
        return f"every {n} {unit}s"

    m = re.fullmatch(r"every\s+([a-z,\s]+)", raw)
    if m:
        parts = [p.strip() for p in m.group(1).split(",")]
        days: list[int] = []
        for p in parts:
            if p not in _WEEKDAYS:
                raise ValueError(f"unknown weekday: {p!r}")
            days.append(_WEEKDAYS[p])
        days = sorted(set(days))
        names = [k for k, v in sorted(_WEEKDAYS.items(), key=lambda kv: kv[1]) if v in days]
        if not names:
            raise ValueError("recurring rule needs at least one weekday")
        return "every " + ",".join(names)

    raise ValueError(f"cannot parse recurrence rule: {rule!r}")


def next_occurrence(rule: str, after: datetime) -> datetime:
    """Return the first datetime strictly greater than ``after`` that matches."""
    canonical = normalize(rule)
    if canonical == "daily":
        return after + timedelta(days=1)
    if canonical == "weekly":
        return after + timedelta(weeks=1)
    if canonical == "monthly":
        return _add_months(after, 1)

    m = re.fullmatch(r"every (\d+) (day|week|month)s", canonical)
    if m:
        n = int(m.group(1))
        unit = m.group(2)
        if unit == "day":
            return after + timedelta(days=n)
        if unit == "week":
            return after + timedelta(weeks=n)
        return _add_months(after, n)

    m = re.fullmatch(r"every ([a-z,]+)", canonical)
    if m:
        days = {_WEEKDAYS[name] for name in m.group(1).split(",")}
        for offset in range(1, 15):
            candidate = after + timedelta(days=offset)
            if candidate.weekday() in days:
                return candidate
        raise RuntimeError("unreachable")

    raise ValueError(f"cannot compute next occurrence for {rule!r}")


def _add_months(dt: datetime, n: int) -> datetime:
    m = dt.month - 1 + n
    year = dt.year + m // 12
    month = m % 12 + 1
    # Clamp day to the last valid day of the target month.
    day = min(dt.day, _days_in_month(year, month))
    return dt.replace(year=year, month=month, day=day)


def _days_in_month(year: int, month: int) -> int:
    if month == 12:
        next_month = datetime(year + 1, 1, 1)
    else:
        next_month = datetime(year, month + 1, 1)
    return (next_month - timedelta(days=1)).day


def spawn_next(task: Task) -> Task | None:
    """Given a just-completed recurring task, return its next instance.

    Returns None for non-recurring tasks. The new task has status=open and
    a shifted due_at; the previous instance is left untouched.
    """
    if not task.recur_rule:
        return None
    if task.due_at is None:
        return None
    next_due = next_occurrence(task.recur_rule, task.due_at)
    # Build a fresh instance via dataclass replace.
    from dataclasses import replace
    from .models import Status, utcnow
    return replace(
        task,
        id=None,
        status=Status.OPEN,
        due_at=next_due,
        completed_at=None,
        created_at=utcnow(),
    )


def rules_from(tasks: Iterable[Task]) -> list[tuple[int, str]]:
    """Debug helper — list (id, rule) for tasks with a recurrence rule."""
    return [(t.id or 0, t.recur_rule) for t in tasks if t.recur_rule]
