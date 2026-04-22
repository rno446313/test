"""Composable filters and a tiny query DSL for task lists.

A query string is zero or more space-separated terms, each of which is
one of:

    <word>                plain substring match on title/notes
    "quoted phrase"       substring, phrase-preserved
    tag:work              task has tag 'work'
    -tag:personal         task must NOT have tag 'personal'
    prio:high             priority at least this level
    status:open|done|cancelled|all
    due:<today|overdue|week|none>
    created:>=2026-04-01  created after date (>=, <=, >, <, =)

Multiple terms AND together. The DSL is intentionally minimal — no OR,
no parentheses — because a todo list doesn't need SQL.
"""
from __future__ import annotations

import re
import shlex
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Callable, Iterable

from .dates import parse as parse_date
from .models import Priority, Status, Task


Predicate = Callable[[Task], bool]


@dataclass
class Query:
    predicates: list[Predicate]

    def match(self, task: Task) -> bool:
        return all(p(task) for p in self.predicates)

    def apply(self, tasks: Iterable[Task]) -> list[Task]:
        return [t for t in tasks if self.match(t)]


def _substring(term: str) -> Predicate:
    needle = term.lower()
    def p(t: Task) -> bool:
        return needle in t.title.lower() or needle in (t.notes or "").lower()
    return p


def _tag_eq(name: str, *, negate: bool = False) -> Predicate:
    name = name.lower()
    def p(t: Task) -> bool:
        has = name in t.tags
        return (not has) if negate else has
    return p


def _priority_at_least(value: str) -> Predicate:
    target = Priority.parse(value)
    return lambda t: int(t.priority) >= int(target)


_VALID_STATUS = {Status.OPEN, Status.DONE, Status.CANCELLED, "all"}


def _status_is(value: str) -> Predicate:
    value = value.lower()
    if value not in _VALID_STATUS:
        raise ValueError(f"unknown status: {value!r}")
    if value == "all":
        return lambda t: True
    return lambda t: t.status == value


def _due(value: str) -> Predicate:
    value = value.lower()
    if value == "none":
        return lambda t: t.due_at is None
    if value == "overdue":
        return lambda t: t.is_overdue
    if value == "today":
        def p(t: Task) -> bool:
            if t.due_at is None:
                return False
            today = datetime.now(timezone.utc).date()
            return t.due_at.astimezone(timezone.utc).date() == today
        return p
    if value == "week":
        def p(t: Task) -> bool:
            if t.due_at is None:
                return False
            now = datetime.now(timezone.utc)
            return now <= t.due_at <= now + timedelta(days=7)
        return p
    raise ValueError(f"unknown due filter: {value!r}")


_CREATED_RE = re.compile(r"^(<=|>=|<|>|=)?(.+)$")


def _created(value: str) -> Predicate:
    m = _CREATED_RE.match(value)
    if not m:
        raise ValueError(f"bad created filter: {value!r}")
    op, date_expr = m.groups()
    op = op or "="
    target = parse_date(date_expr)
    def p(t: Task) -> bool:
        c = t.created_at
        if c.tzinfo is None:
            c = c.replace(tzinfo=timezone.utc)
        if op == "=":
            return c.date() == target.date()
        if op == ">":
            return c > target
        if op == ">=":
            return c >= target
        if op == "<":
            return c < target
        if op == "<=":
            return c <= target
        return False
    return p


def parse_query(text: str) -> Query:
    if not text or not text.strip():
        return Query(predicates=[])
    tokens = shlex.split(text)
    preds: list[Predicate] = []
    saw_status_or_done_flag = False
    for raw in tokens:
        negate = raw.startswith("-") and ":" in raw
        token = raw[1:] if negate else raw
        if ":" in token:
            key, _, value = token.partition(":")
            key = key.lower()
            if key == "tag":
                preds.append(_tag_eq(value, negate=negate))
            elif key == "prio" or key == "priority":
                if negate:
                    raise ValueError("prio: cannot be negated")
                preds.append(_priority_at_least(value))
            elif key == "status":
                if negate:
                    raise ValueError("status: cannot be negated")
                preds.append(_status_is(value))
                saw_status_or_done_flag = True
            elif key == "due":
                if negate:
                    raise ValueError("due: cannot be negated; use status:done")
                preds.append(_due(value))
            elif key == "created":
                if negate:
                    raise ValueError("created: cannot be negated")
                preds.append(_created(value))
            else:
                # unknown key → treat as substring match so weird titles still work
                preds.append(_substring(raw))
        else:
            if negate:  # e.g. "-foo"
                raise ValueError("-<word> negation is only allowed on keyed filters")
            preds.append(_substring(raw))
    # If no explicit status filter was given, default to open-only.
    if not saw_status_or_done_flag:
        preds.insert(0, _status_is(Status.OPEN))
    return Query(predicates=preds)
