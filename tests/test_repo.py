"""Tests for the TaskRepository CRUD + tags."""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

from tdx.models import Priority, Status, Task


def _make(title="t", **kw) -> Task:
    return Task(id=None, title=title, **kw)


def test_add_and_get(repo):
    saved = repo.add(_make("hello"))
    assert saved.id is not None
    fetched = repo.get(saved.id)
    assert fetched == saved


def test_add_with_tags_normalised(repo):
    t = _make("x").with_tags(["Work", " urgent ", "WORK"])
    saved = repo.add(t)
    # tags are lowercased, trimmed, de-duplicated, sorted
    assert saved.tags == ("urgent", "work")


def test_update_round_trip(repo):
    saved = repo.add(_make("hello", priority=Priority.LOW))
    from dataclasses import replace
    updated = repo.update(replace(saved, title="world", priority=Priority.HIGH))
    assert updated.title == "world"
    assert updated.priority == Priority.HIGH
    # reload to prove it was persisted
    assert repo.get(saved.id).title == "world"


def test_update_replaces_tags(repo):
    saved = repo.add(_make("t").with_tags(["a", "b", "c"]))
    from dataclasses import replace
    repo.update(replace(saved, tags=("a", "d")))
    assert repo.get(saved.id).tags == ("a", "d")


def test_delete_cascades_tags(repo, conn):
    saved = repo.add(_make("t").with_tags(["x", "y"]))
    assert repo.delete(saved.id) is True
    link_count = conn.execute("SELECT COUNT(*) FROM task_tags").fetchone()[0]
    assert link_count == 0


def test_mark_done_sets_completed_at(repo):
    saved = repo.add(_make("t"))
    done = repo.mark_done(saved.id)
    assert done.status == Status.DONE
    assert done.completed_at is not None


def test_mark_done_with_recurrence_spawns_next(repo):
    due = datetime(2026, 5, 1, 9, 0, tzinfo=timezone.utc)
    saved = repo.add(_make("standup", due_at=due, recur_rule="daily"))
    repo.mark_done(saved.id)
    all_tasks = repo.all()
    # one done, one open (next instance)
    assert {t.status for t in all_tasks} == {Status.OPEN, Status.DONE}
    open_task = next(t for t in all_tasks if t.status == Status.OPEN)
    assert open_task.due_at == datetime(2026, 5, 2, 9, 0, tzinfo=timezone.utc)


def test_migration_idempotent(tmp_db):
    from tdx.storage import connect
    c1 = connect(tmp_db)
    c1.close()
    # Re-opening should not re-apply migrations.
    c2 = connect(tmp_db)
    row = c2.execute("SELECT MAX(version) FROM schema_version").fetchone()
    assert int(row[0]) == 1
    c2.close()
