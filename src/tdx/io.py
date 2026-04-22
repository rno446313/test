"""JSON import / export.

Export produces a stable, human-readable JSON document of the full task
set (including tags). Import is additive: existing tasks are matched by
id when possible, otherwise inserted as new. IDs from the input file are
not preserved — SQLite autoincrements new rows — so imports are safe
across databases.
"""
from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime
from typing import Any, Iterable

from .models import Priority, Status, Task, from_iso, iso, utcnow
from .repo import TaskRepository


SCHEMA_VERSION = 1


def _task_to_dict(task: Task) -> dict[str, Any]:
    return {
        "id": task.id,
        "title": task.title,
        "notes": task.notes,
        "priority": int(task.priority),
        "status": task.status,
        "due_at": iso(task.due_at),
        "created_at": iso(task.created_at),
        "completed_at": iso(task.completed_at),
        "recur_rule": task.recur_rule,
        "tags": list(task.tags),
    }


def _task_from_dict(data: dict[str, Any]) -> Task:
    return Task(
        id=None,  # ids are re-issued on import
        title=data["title"],
        notes=data.get("notes", ""),
        priority=Priority(int(data.get("priority", Priority.NORMAL))),
        status=data.get("status", Status.OPEN),
        due_at=from_iso(data.get("due_at")),
        created_at=from_iso(data.get("created_at")) or utcnow(),
        completed_at=from_iso(data.get("completed_at")),
        recur_rule=data.get("recur_rule"),
        tags=tuple(data.get("tags", [])),
    )


def dumps(tasks: Iterable[Task]) -> str:
    payload = {
        "schema": SCHEMA_VERSION,
        "exported_at": iso(utcnow()),
        "tasks": [_task_to_dict(t) for t in tasks],
    }
    return json.dumps(payload, indent=2, ensure_ascii=False)


def loads(text: str) -> list[Task]:
    data = json.loads(text)
    if not isinstance(data, dict) or "tasks" not in data:
        raise ValueError("invalid tdx export: missing 'tasks' array")
    schema = int(data.get("schema", 0))
    if schema > SCHEMA_VERSION:
        raise ValueError(
            f"export schema v{schema} is newer than this build "
            f"(v{SCHEMA_VERSION}); upgrade tdx to import"
        )
    return [_task_from_dict(row) for row in data["tasks"]]


def import_into(repo: TaskRepository, tasks: Iterable[Task]) -> int:
    """Insert each task into the repository. Returns the count inserted."""
    count = 0
    for t in tasks:
        repo.add(t)
        count += 1
    return count
