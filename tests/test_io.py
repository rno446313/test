"""Tests for JSON import/export."""
from __future__ import annotations

import json
from datetime import datetime, timezone

import pytest

from tdx import io as tdx_io
from tdx.models import Priority, Status, Task


def test_export_shape(repo):
    repo.add(Task(id=None, title="a", priority=Priority.HIGH,
                  due_at=datetime(2026, 5, 1, tzinfo=timezone.utc),
                  tags=("work",)))
    text = tdx_io.dumps(repo.all())
    data = json.loads(text)
    assert data["schema"] == 1
    assert len(data["tasks"]) == 1
    assert data["tasks"][0]["tags"] == ["work"]


def test_roundtrip(repo, tmp_path):
    repo.add(Task(id=None, title="写周报", priority=Priority.HIGH, tags=("work",)))
    repo.add(Task(id=None, title="tennis", recur_rule="weekly",
                  due_at=datetime(2026, 5, 3, tzinfo=timezone.utc)))
    payload = tdx_io.dumps(repo.all())

    # Feed into a fresh repo.
    from tdx.storage import connect
    from tdx.repo import TaskRepository
    c2 = connect(str(tmp_path / "other.db"))
    repo2 = TaskRepository(c2)
    tasks = tdx_io.loads(payload)
    n = tdx_io.import_into(repo2, tasks)
    assert n == 2

    titles = {t.title for t in repo2.all()}
    assert titles == {"写周报", "tennis"}


def test_loads_rejects_future_schema():
    payload = json.dumps({"schema": 999, "tasks": []})
    with pytest.raises(ValueError):
        tdx_io.loads(payload)


def test_loads_rejects_missing_tasks_key():
    with pytest.raises(ValueError):
        tdx_io.loads('{"schema": 1}')
