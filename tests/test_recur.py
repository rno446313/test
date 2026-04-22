"""Tests for recurrence rules."""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

from tdx.recur import next_occurrence, normalize


def test_normalize_basic():
    assert normalize("daily") == "daily"
    assert normalize("WEEKLY") == "weekly"
    assert normalize("every 2 days") == "every 2 days"
    assert normalize("every 1 week") == "every 1 weeks"


def test_normalize_weekdays_sorted():
    # input order should be normalised to mon,wed,fri ordering
    assert normalize("every fri,mon,wed") == "every mon,wed,fri"


def test_normalize_rejects_garbage():
    with pytest.raises(ValueError):
        normalize("sometimes")
    with pytest.raises(ValueError):
        normalize("every 0 days")
    with pytest.raises(ValueError):
        normalize("every funday")


def test_next_daily():
    t = datetime(2026, 5, 1, 9, 0, tzinfo=timezone.utc)
    assert next_occurrence("daily", t) == datetime(2026, 5, 2, 9, 0, tzinfo=timezone.utc)


def test_next_every_n_days():
    t = datetime(2026, 5, 1, 9, 0, tzinfo=timezone.utc)
    assert next_occurrence("every 3 days", t) == datetime(2026, 5, 4, 9, 0, tzinfo=timezone.utc)


def test_next_monthly_clamps_day():
    # Jan 31 + 1 month -> Feb 28 (2026 not a leap year)
    t = datetime(2026, 1, 31, 9, 0, tzinfo=timezone.utc)
    assert next_occurrence("monthly", t) == datetime(2026, 2, 28, 9, 0, tzinfo=timezone.utc)


def test_next_weekday_set():
    # Wed 2026-04-22 -> next in {mon,wed,fri} is Fri 2026-04-24
    t = datetime(2026, 4, 22, 9, 0, tzinfo=timezone.utc)
    assert next_occurrence("every mon,wed,fri", t) == datetime(2026, 4, 24, 9, 0, tzinfo=timezone.utc)


def test_spawn_next_returns_none_without_rule():
    from tdx.models import Task
    from tdx.recur import spawn_next
    t = Task(id=1, title="t")
    assert spawn_next(t) is None
