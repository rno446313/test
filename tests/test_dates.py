"""Tests for the natural-language date parser."""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

from tdx.dates import parse


# Fixed reference: Wed 2026-04-22 10:00 UTC.
NOW = datetime(2026, 4, 22, 10, 0, tzinfo=timezone.utc)


@pytest.mark.parametrize(
    "expr,expected",
    [
        ("today", datetime(2026, 4, 22, 9, 0, tzinfo=timezone.utc)),
        ("tomorrow", datetime(2026, 4, 23, 9, 0, tzinfo=timezone.utc)),
        ("yesterday", datetime(2026, 4, 21, 9, 0, tzinfo=timezone.utc)),
        ("tonight", datetime(2026, 4, 22, 20, 0, tzinfo=timezone.utc)),
        # Wed -> Fri is +2 days
        ("friday", datetime(2026, 4, 24, 9, 0, tzinfo=timezone.utc)),
        # 'last friday' from Wed rolls back to previous Friday (-5 days)
        ("last friday", datetime(2026, 4, 17, 9, 0, tzinfo=timezone.utc)),
        # relative durations
        ("in 3 days", datetime(2026, 4, 25, 10, 0, tzinfo=timezone.utc)),
        ("in 1 hour 30 minutes", datetime(2026, 4, 22, 11, 30, tzinfo=timezone.utc)),
        ("in 2 weeks", datetime(2026, 5, 6, 10, 0, tzinfo=timezone.utc)),
        # ISO
        ("2026-05-01", datetime(2026, 5, 1, 9, 0, tzinfo=timezone.utc)),
        ("2026-05-01 14:30", datetime(2026, 5, 1, 14, 30, tzinfo=timezone.utc)),
        ("2026-05-01T14:30:00", datetime(2026, 5, 1, 14, 30, tzinfo=timezone.utc)),
    ],
)
def test_parse_known_forms(expr, expected):
    assert parse(expr, now=NOW) == expected


def test_bare_time_rolls_forward_when_past():
    # 05:00 today is already past NOW=10:00, so should become tomorrow 5am.
    assert parse("5am", now=NOW) == datetime(2026, 4, 23, 5, 0, tzinfo=timezone.utc)


def test_bare_time_uses_today_when_future():
    assert parse("11pm", now=NOW) == datetime(2026, 4, 22, 23, 0, tzinfo=timezone.utc)


def test_tomorrow_with_time():
    assert parse("tomorrow 5pm", now=NOW) == datetime(2026, 4, 23, 17, 0, tzinfo=timezone.utc)


def test_weekday_with_time():
    assert parse("fri 09:30", now=NOW) == datetime(2026, 4, 24, 9, 30, tzinfo=timezone.utc)


def test_short_md_rolls_year_when_past():
    # 2/1 from Wed Apr 22 2026 should be Feb 1, 2027 (past this year).
    got = parse("2/1", now=NOW)
    assert got.year == 2027
    assert (got.month, got.day) == (2, 1)


def test_unknown_raises():
    with pytest.raises(ValueError):
        parse("banana", now=NOW)


def test_empty_raises():
    with pytest.raises(ValueError):
        parse("", now=NOW)


def test_invalid_time_raises():
    with pytest.raises(ValueError):
        parse("2026-05-01 25:00", now=NOW)
