"""Domain model for a task."""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from enum import IntEnum
from typing import Iterable


class Priority(IntEnum):
    LOW = 1
    NORMAL = 2
    HIGH = 3
    URGENT = 4

    @classmethod
    def parse(cls, value: str | int | None) -> "Priority":
        if value is None:
            return cls.NORMAL
        if isinstance(value, int):
            return cls(value)
        key = value.strip().lower()
        for p in cls:
            if p.name.lower() == key or str(p.value) == key:
                return p
        # single-letter shorthand
        shorthand = {"l": cls.LOW, "n": cls.NORMAL, "h": cls.HIGH, "u": cls.URGENT}
        if key in shorthand:
            return shorthand[key]
        raise ValueError(f"unknown priority: {value!r}")


class Status(str):
    OPEN = "open"
    DONE = "done"
    CANCELLED = "cancelled"


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()


def from_iso(value: str | None) -> datetime | None:
    if value is None:
        return None
    return datetime.fromisoformat(value)


@dataclass(frozen=True)
class Task:
    id: int | None
    title: str
    notes: str = ""
    priority: Priority = Priority.NORMAL
    status: str = Status.OPEN
    due_at: datetime | None = None
    created_at: datetime = field(default_factory=utcnow)
    completed_at: datetime | None = None
    recur_rule: str | None = None
    tags: tuple[str, ...] = ()

    def with_tags(self, tags: Iterable[str]) -> "Task":
        return replace(self, tags=tuple(sorted({t.strip().lower() for t in tags if t.strip()})))

    @property
    def is_open(self) -> bool:
        return self.status == Status.OPEN

    @property
    def is_overdue(self) -> bool:
        if not self.is_open or self.due_at is None:
            return False
        return self.due_at < utcnow()
