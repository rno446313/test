"""Repository: persistence operations for Task aggregates.

Translates between the flat SQL rows and the :class:`Task` dataclass,
including the many-to-many tag relationship.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime
from typing import Iterable

from .models import Priority, Status, Task, from_iso, iso, utcnow
from .storage import transaction


class TaskRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    # --- read ---------------------------------------------------------------

    def get(self, task_id: int) -> Task | None:
        row = self.conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if row is None:
            return None
        return self._hydrate(row)

    def all(self) -> list[Task]:
        rows = self.conn.execute("SELECT * FROM tasks ORDER BY id").fetchall()
        return [self._hydrate(r) for r in rows]

    # --- write --------------------------------------------------------------

    def add(self, task: Task) -> Task:
        with transaction(self.conn):
            cur = self.conn.execute(
                """
                INSERT INTO tasks(title, notes, priority, status, due_at,
                                  created_at, completed_at, recur_rule)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    task.title,
                    task.notes,
                    int(task.priority),
                    task.status,
                    iso(task.due_at),
                    iso(task.created_at or utcnow()),
                    iso(task.completed_at),
                    task.recur_rule,
                ),
            )
            task_id = int(cur.lastrowid)
            self._replace_tags(task_id, task.tags)
        saved = self.get(task_id)
        assert saved is not None
        return saved

    def update(self, task: Task) -> Task:
        if task.id is None:
            raise ValueError("cannot update task without id")
        with transaction(self.conn):
            self.conn.execute(
                """
                UPDATE tasks
                   SET title = ?, notes = ?, priority = ?, status = ?,
                       due_at = ?, completed_at = ?, recur_rule = ?
                 WHERE id = ?
                """,
                (
                    task.title,
                    task.notes,
                    int(task.priority),
                    task.status,
                    iso(task.due_at),
                    iso(task.completed_at),
                    task.recur_rule,
                    task.id,
                ),
            )
            self._replace_tags(task.id, task.tags)
        saved = self.get(task.id)
        assert saved is not None
        return saved

    def delete(self, task_id: int) -> bool:
        with transaction(self.conn):
            cur = self.conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        return cur.rowcount > 0

    def mark_done(self, task_id: int, at: datetime | None = None) -> Task | None:
        task = self.get(task_id)
        if task is None:
            return None
        updated = Task(
            id=task.id,
            title=task.title,
            notes=task.notes,
            priority=task.priority,
            status=Status.DONE,
            due_at=task.due_at,
            created_at=task.created_at,
            completed_at=at or utcnow(),
            recur_rule=task.recur_rule,
            tags=task.tags,
        )
        saved = self.update(updated)
        # Spawn next instance for recurring tasks.
        from .recur import spawn_next
        nxt = spawn_next(saved)
        if nxt is not None:
            self.add(nxt)
        return saved

    # --- tags ---------------------------------------------------------------

    def _replace_tags(self, task_id: int, tags: Iterable[str]) -> None:
        self.conn.execute("DELETE FROM task_tags WHERE task_id = ?", (task_id,))
        for name in tags:
            cur = self.conn.execute(
                "INSERT OR IGNORE INTO tags(name) VALUES (?)", (name,)
            )
            if cur.rowcount == 0:
                row = self.conn.execute(
                    "SELECT id FROM tags WHERE name = ?", (name,)
                ).fetchone()
                tag_id = int(row["id"])
            else:
                tag_id = int(cur.lastrowid)
            self.conn.execute(
                "INSERT OR IGNORE INTO task_tags(task_id, tag_id) VALUES (?, ?)",
                (task_id, tag_id),
            )

    def _tags_for(self, task_id: int) -> tuple[str, ...]:
        rows = self.conn.execute(
            """
            SELECT t.name
              FROM tags t
              JOIN task_tags tt ON tt.tag_id = t.id
             WHERE tt.task_id = ?
             ORDER BY t.name
            """,
            (task_id,),
        ).fetchall()
        return tuple(r["name"] for r in rows)

    # --- hydration ----------------------------------------------------------

    def _hydrate(self, row: sqlite3.Row) -> Task:
        return Task(
            id=int(row["id"]),
            title=row["title"],
            notes=row["notes"] or "",
            priority=Priority(int(row["priority"])),
            status=row["status"],
            due_at=from_iso(row["due_at"]),
            created_at=from_iso(row["created_at"]) or utcnow(),
            completed_at=from_iso(row["completed_at"]),
            recur_rule=row["recur_rule"],
            tags=self._tags_for(int(row["id"])),
        )
