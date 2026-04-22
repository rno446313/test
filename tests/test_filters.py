"""Tests for the query DSL."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from tdx.filters import parse_query
from tdx.models import Priority, Status, Task


def _t(id, title, **kw) -> Task:
    return Task(id=id, title=title, **kw)


@pytest.fixture
def tasks():
    now = datetime.now(timezone.utc)
    return [
        _t(1, "write blog", priority=Priority.HIGH,
           tags=("work", "writing")),
        _t(2, "buy milk", priority=Priority.LOW,
           tags=("personal",)),
        _t(3, "review PR", priority=Priority.URGENT,
           tags=("work",), due_at=now + timedelta(hours=2)),
        _t(4, "study Rust", priority=Priority.NORMAL,
           tags=("learning",)),
        _t(5, "ancient thing", priority=Priority.LOW,
           tags=("work",), status=Status.DONE,
           completed_at=now - timedelta(days=3)),
    ]


def test_empty_query_returns_open_only(tasks):
    q = parse_query("")
    got = q.apply(tasks)
    assert {t.id for t in got} == {1, 2, 3, 4}  # 5 is done


def test_tag_filter(tasks):
    q = parse_query("tag:work")
    assert {t.id for t in q.apply(tasks)} == {1, 3}


def test_tag_and_priority(tasks):
    q = parse_query("tag:work prio:high")
    assert {t.id for t in q.apply(tasks)} == {1, 3}  # urgent >= high


def test_negated_tag(tasks):
    q = parse_query("-tag:work")
    assert {t.id for t in q.apply(tasks)} == {2, 4}


def test_substring(tasks):
    q = parse_query("rust")
    assert {t.id for t in q.apply(tasks)} == {4}


def test_status_all(tasks):
    q = parse_query("status:all tag:work")
    assert {t.id for t in q.apply(tasks)} == {1, 3, 5}


def test_status_done(tasks):
    q = parse_query("status:done")
    assert {t.id for t in q.apply(tasks)} == {5}


def test_due_week(tasks):
    q = parse_query("due:week")
    assert {t.id for t in q.apply(tasks)} == {3}


def test_unknown_status_raises():
    with pytest.raises(ValueError):
        parse_query("status:pending")


def test_quoted_phrase(tasks):
    q = parse_query('"buy milk"')
    assert {t.id for t in q.apply(tasks)} == {2}
