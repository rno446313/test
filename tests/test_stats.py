"""Tests for productivity statistics."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pytest

from tdx.models import Priority, Status, Task
from tdx.stats import compute_stats, render_heatmap


def _done(id, completed_at):
    return Task(id=id, title=f"t{id}", priority=Priority.NORMAL,
                status=Status.DONE, completed_at=completed_at)


def test_counts_and_streaks():
    today = date(2026, 4, 22)
    tasks = [
        _done(1, datetime.combine(today, datetime.min.time(), tzinfo=timezone.utc)),
        _done(2, datetime.combine(today - timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc)),
        _done(3, datetime.combine(today - timedelta(days=2), datetime.min.time(), tzinfo=timezone.utc)),
        # gap here
        _done(4, datetime.combine(today - timedelta(days=10), datetime.min.time(), tzinfo=timezone.utc)),
        Task(id=5, title="open", priority=Priority.NORMAL),
    ]
    stats = compute_stats(tasks, today=today)
    assert stats.total_open == 1
    assert stats.total_done == 4
    assert stats.completed_last_7_days == 3
    assert stats.current_streak_days == 3
    assert stats.longest_streak_days == 3


def test_empty_stats():
    stats = compute_stats([], today=date(2026, 4, 22))
    assert stats.total_open == 0
    assert stats.current_streak_days == 0
    assert stats.longest_streak_days == 0


def test_heatmap_renders_without_error():
    today = date(2026, 4, 22)
    by_day = {today - timedelta(days=i): (i % 5) for i in range(60)}
    out = render_heatmap(by_day, weeks=12, today=today)
    assert "less" in out and "more" in out
    # 7 data rows + header + blank + legend
    assert len(out.splitlines()) >= 9
