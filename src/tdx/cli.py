"""Command-line interface for tdx."""
from __future__ import annotations

import argparse
import sys
from typing import Sequence

from . import __version__
from .dates import parse as parse_date
from .filters import parse_query
from .models import Priority, Status, Task, utcnow
from .render import render_tasks, style, Ansi
from .repo import TaskRepository
from .stats import compute_stats, render_heatmap, render_summary
from .storage import connect


def _split_tags(value: str | None) -> tuple[str, ...]:
    if not value:
        return ()
    return tuple(t.strip().lower() for t in value.split(",") if t.strip())


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="tdx",
        description="A fast terminal todo manager.",
    )
    p.add_argument("--db", help="path to the SQLite database (default: $TDX_DB or ~/.local/share/tdx/tdx.db)")
    p.add_argument("--version", action="version", version=f"tdx {__version__}")

    sub = p.add_subparsers(dest="cmd", required=False)

    # add
    a = sub.add_parser("add", help="add a new task")
    a.add_argument("title", nargs="+", help="task title")
    a.add_argument("-p", "--priority", default="normal",
                   help="priority: low|normal|high|urgent (or l/n/h/u)")
    a.add_argument("-d", "--due", help="due date, natural language or ISO")
    a.add_argument("-t", "--tags", help="comma-separated tags")
    a.add_argument("-n", "--notes", default="", help="free-form notes")
    a.add_argument("-r", "--recur", help="recurrence rule: daily|weekly|monthly|every N days|every mon,wed,fri")

    # list / ls
    ls = sub.add_parser("list", aliases=["ls"], help="list tasks")
    ls.add_argument("-a", "--all", action="store_true", help="include done/cancelled")
    ls.add_argument("-t", "--tag", action="append", default=[], help="filter by tag (repeatable)")
    ls.add_argument("query", nargs="*", help="query terms (e.g. tag:work prio:high due:week)")

    # find
    fi = sub.add_parser("find", help="search tasks with a mini query DSL")
    fi.add_argument("query", nargs="+", help="query terms")

    # done
    dn = sub.add_parser("done", help="mark task(s) as done")
    dn.add_argument("ids", nargs="+", type=int)

    # rm
    rm = sub.add_parser("rm", help="delete task(s)")
    rm.add_argument("ids", nargs="+", type=int)

    # edit
    ed = sub.add_parser("edit", help="edit a task")
    ed.add_argument("id", type=int)
    ed.add_argument("--title")
    ed.add_argument("-p", "--priority")
    ed.add_argument("-d", "--due")
    ed.add_argument("-t", "--tags", help="comma-separated tags (replaces existing)")
    ed.add_argument("-n", "--notes")
    ed.add_argument("--clear-due", action="store_true")
    ed.add_argument("-r", "--recur", help="recurrence rule (empty string clears)")

    # show
    sh = sub.add_parser("show", help="show task detail")
    sh.add_argument("id", type=int)

    # stats
    st = sub.add_parser("stats", help="print productivity summary and heatmap")
    st.add_argument("--weeks", type=int, default=26, help="how many weeks back to draw")
    st.add_argument("--no-heatmap", action="store_true")

    # export / import
    ex = sub.add_parser("export", help="dump all tasks as JSON to stdout or a file")
    ex.add_argument("-o", "--output", help="output path; defaults to stdout")

    im = sub.add_parser("import", help="load tasks from a JSON file into the current database")
    im.add_argument("path", help="path to a tdx JSON export")

    return p


def _echo(msg: str) -> None:
    print(msg)


def _error(msg: str) -> None:
    print(style(f"error: {msg}", Ansi.RED, stream=sys.stderr), file=sys.stderr)


def _cmd_add(args, repo: TaskRepository) -> int:
    title = " ".join(args.title).strip()
    if not title:
        _error("title is required")
        return 2
    try:
        priority = Priority.parse(args.priority)
    except ValueError as exc:
        _error(str(exc))
        return 2
    due = None
    if args.due:
        try:
            due = parse_date(args.due)
        except ValueError as exc:
            _error(f"bad --due: {exc}")
            return 2
    recur_rule = None
    if args.recur:
        from .recur import normalize as normalize_recur
        try:
            recur_rule = normalize_recur(args.recur)
        except ValueError as exc:
            _error(f"bad --recur: {exc}")
            return 2
        if due is None:
            _error("--recur requires --due")
            return 2
    task = Task(
        id=None,
        title=title,
        notes=args.notes or "",
        priority=priority,
        due_at=due,
        created_at=utcnow(),
        recur_rule=recur_rule,
    ).with_tags(_split_tags(args.tags))
    saved = repo.add(task)
    _echo(style(f"added #{saved.id}: {saved.title}", Ansi.GREEN))
    return 0


def _cmd_list(args, repo: TaskRepository) -> int:
    tasks = repo.all()
    # Build a query string from flags + positional terms.
    parts: list[str] = []
    if args.all:
        parts.append("status:all")
    for tag in args.tag:
        parts.append(f"tag:{tag}")
    parts.extend(getattr(args, "query", []) or [])
    try:
        query = parse_query(" ".join(parts))
    except ValueError as exc:
        _error(str(exc))
        return 2
    tasks = query.apply(tasks)
    # open first, then by priority desc, then due asc (None last), then id
    def key(t: Task):
        is_done = t.status != Status.OPEN
        due_key = t.due_at.timestamp() if t.due_at else float("inf")
        return (is_done, -int(t.priority), due_key, t.id or 0)
    tasks.sort(key=key)
    _echo(render_tasks(tasks))
    return 0


def _cmd_find(args, repo: TaskRepository) -> int:
    try:
        query = parse_query(" ".join(args.query))
    except ValueError as exc:
        _error(str(exc))
        return 2
    tasks = query.apply(repo.all())
    tasks.sort(key=lambda t: (t.status != Status.OPEN, -int(t.priority), t.id or 0))
    _echo(render_tasks(tasks))
    return 0


def _cmd_done(args, repo: TaskRepository) -> int:
    rc = 0
    for tid in args.ids:
        t = repo.mark_done(tid)
        if t is None:
            _error(f"no such task #{tid}")
            rc = 1
        else:
            _echo(style(f"done #{t.id}: {t.title}", Ansi.GREEN))
    return rc


def _cmd_rm(args, repo: TaskRepository) -> int:
    rc = 0
    for tid in args.ids:
        if repo.delete(tid):
            _echo(style(f"deleted #{tid}", Ansi.GREY))
        else:
            _error(f"no such task #{tid}")
            rc = 1
    return rc


def _cmd_edit(args, repo: TaskRepository) -> int:
    task = repo.get(args.id)
    if task is None:
        _error(f"no such task #{args.id}")
        return 1
    kwargs = {}
    if args.title is not None:
        kwargs["title"] = args.title
    if args.priority is not None:
        kwargs["priority"] = Priority.parse(args.priority)
    if args.notes is not None:
        kwargs["notes"] = args.notes
    if args.clear_due:
        kwargs["due_at"] = None
    elif args.due is not None:
        kwargs["due_at"] = parse_date(args.due)
    if args.recur is not None:
        if args.recur == "":
            kwargs["recur_rule"] = None
        else:
            from .recur import normalize as normalize_recur
            kwargs["recur_rule"] = normalize_recur(args.recur)

    from dataclasses import replace
    updated = replace(task, **kwargs)
    if args.tags is not None:
        updated = updated.with_tags(_split_tags(args.tags))
    saved = repo.update(updated)
    _echo(style(f"updated #{saved.id}", Ansi.GREEN))
    return 0


def _cmd_show(args, repo: TaskRepository) -> int:
    task = repo.get(args.id)
    if task is None:
        _error(f"no such task #{args.id}")
        return 1
    _echo(render_tasks([task]))
    if task.notes:
        _echo("")
        _echo(style("notes:", Ansi.DIM))
        _echo(task.notes)
    return 0


def _cmd_stats(args, repo: TaskRepository) -> int:
    stats = compute_stats(repo.all())
    _echo(render_summary(stats))
    if not args.no_heatmap:
        _echo("")
        _echo(render_heatmap(stats.by_day, weeks=args.weeks))
    return 0


def _cmd_export(args, repo: TaskRepository) -> int:
    from . import io as tdx_io
    text = tdx_io.dumps(repo.all())
    if args.output:
        from pathlib import Path
        Path(args.output).write_text(text, encoding="utf-8")
        _echo(style(f"wrote {args.output}", Ansi.GREEN))
    else:
        sys.stdout.write(text)
        sys.stdout.write("\n")
    return 0


def _cmd_import(args, repo: TaskRepository) -> int:
    from pathlib import Path
    from . import io as tdx_io
    text = Path(args.path).read_text(encoding="utf-8")
    try:
        tasks = tdx_io.loads(text)
    except ValueError as exc:
        _error(str(exc))
        return 2
    n = tdx_io.import_into(repo, tasks)
    _echo(style(f"imported {n} tasks", Ansi.GREEN))
    return 0


COMMANDS = {
    "add": _cmd_add,
    "list": _cmd_list,
    "ls": _cmd_list,
    "find": _cmd_find,
    "done": _cmd_done,
    "rm": _cmd_rm,
    "edit": _cmd_edit,
    "show": _cmd_show,
    "stats": _cmd_stats,
    "export": _cmd_export,
    "import": _cmd_import,
}


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    cmd = args.cmd or "list"
    conn = connect(args.db)
    try:
        handler = COMMANDS[cmd]
        return handler(args, TaskRepository(conn))
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
