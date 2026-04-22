"""SQLite storage layer with a lightweight migration runner.

The database is lazily opened on first use. A single table ``schema_version``
tracks which migrations have been applied so upgrades are idempotent.
"""
from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator


DEFAULT_DB_ENV = "TDX_DB"
DEFAULT_DB_PATH = Path.home() / ".local" / "share" / "tdx" / "tdx.db"


MIGRATIONS: list[tuple[int, str]] = [
    (
        1,
        """
        CREATE TABLE IF NOT EXISTS tasks (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            title       TEXT    NOT NULL,
            notes       TEXT    NOT NULL DEFAULT '',
            priority    INTEGER NOT NULL DEFAULT 2,
            status      TEXT    NOT NULL DEFAULT 'open',
            due_at      TEXT,
            created_at  TEXT    NOT NULL,
            completed_at TEXT,
            recur_rule  TEXT
        );

        CREATE TABLE IF NOT EXISTS tags (
            id    INTEGER PRIMARY KEY AUTOINCREMENT,
            name  TEXT    NOT NULL UNIQUE
        );

        CREATE TABLE IF NOT EXISTS task_tags (
            task_id  INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
            tag_id   INTEGER NOT NULL REFERENCES tags(id)  ON DELETE CASCADE,
            PRIMARY KEY (task_id, tag_id)
        );

        CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status);
        CREATE INDEX IF NOT EXISTS idx_tasks_due    ON tasks(due_at);
        """,
    ),
]


def resolve_db_path(override: str | os.PathLike[str] | None = None) -> Path:
    """Return the database path, honouring TDX_DB and a caller override."""
    if override is not None:
        return Path(override)
    env = os.environ.get(DEFAULT_DB_ENV)
    if env:
        return Path(env)
    return DEFAULT_DB_PATH


def _ensure_parent(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)


def connect(db_path: str | os.PathLike[str] | None = None) -> sqlite3.Connection:
    """Open (creating if needed) a SQLite connection with safe defaults."""
    path = resolve_db_path(db_path)
    _ensure_parent(path)
    conn = sqlite3.connect(str(path), isolation_level=None, detect_types=sqlite3.PARSE_DECLTYPES)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    _run_migrations(conn)
    return conn


def _run_migrations(conn: sqlite3.Connection) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_version (version INTEGER PRIMARY KEY)"
    )
    row = conn.execute("SELECT COALESCE(MAX(version), 0) FROM schema_version").fetchone()
    current = int(row[0])
    for version, sql in MIGRATIONS:
        if version <= current:
            continue
        # executescript manages its own transaction, so we don't wrap it.
        conn.executescript(sql)
        conn.execute("INSERT INTO schema_version(version) VALUES (?)", (version,))


@contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """Explicit transaction block that rolls back on exception."""
    conn.execute("BEGIN")
    try:
        yield conn
    except Exception:
        conn.execute("ROLLBACK")
        raise
    else:
        conn.execute("COMMIT")
