# tdx

A fast, zero-dependency terminal todo manager written in pure Python 3.10+.

- **Natural-language dates** — `tomorrow 5pm`, `next fri`, `in 3 days`, `2026-05-01 14:00`
- **Priorities, tags, due dates, and recurring tasks** (`daily`, `every mon,wed,fri`, `every 2 weeks`, ...)
- **Mini query DSL** — `tag:work prio:high due:week -tag:blocked`
- **GitHub-style productivity heatmap** with streak tracking
- **JSON import/export** with a versioned schema
- **Zero third-party dependencies** — uses only the standard library. SQLite (WAL) for storage, ANSI for color, east-asian-width-aware tables for CJK alignment
- **Typed, tested** — 57 pytest cases across storage, parser, filters, recurrence, and rendering

## Install

```sh
pip install -e .           # or:  pip install -e '.[dev]'   for tests
```

That exposes the `tdx` command. You can also run it without installing:

```sh
PYTHONPATH=src python3 -m tdx.cli --help
```

## Quick tour

```sh
tdx add "write blog post" -p high -t work,writing -d "tomorrow 5pm"
tdx add "review PR"       -p urgent -t work -d "in 2 hours"
tdx add "standup"         -d "tomorrow 9am" -r daily
tdx add "tennis"          -d friday -r "every tue,thu"

tdx ls                          # open tasks, sorted by priority then due
tdx ls tag:work prio:high       # same, filtered
tdx find "review"               # substring search
tdx find due:overdue            # overdue only
tdx find -- -tag:blocked        # "--" lets you pass a negated filter

tdx done 3
tdx edit 1 --title "publish blog post" --clear-due
tdx show 1

tdx stats                       # summary + heatmap
tdx export -o backup.json
tdx import backup.json
```

## Commands

| Command               | Purpose                                               |
| --------------------- | ----------------------------------------------------- |
| `add TITLE...`        | Add a task. `-p`, `-d`, `-t`, `-n`, `-r` for options. |
| `list [QUERY]` / `ls` | List tasks (defaults to open). Accepts the query DSL. |
| `find QUERY...`       | Full query search. Includes done tasks if asked.      |
| `done ID...`          | Mark as done. Recurring tasks spawn the next one.     |
| `rm ID...`            | Delete tasks.                                         |
| `edit ID ...`         | Update title/priority/due/tags/notes/recurrence.      |
| `show ID`             | Print a single task with its notes.                   |
| `stats`               | Productivity summary + heatmap.                       |
| `export [-o FILE]`    | Dump all tasks as JSON.                               |
| `import PATH`         | Load tasks from a JSON export.                        |

## Query DSL

| Term                       | Meaning                                      |
| -------------------------- | -------------------------------------------- |
| `word`                     | Substring match on title or notes.           |
| `"quoted phrase"`          | Phrase match.                                |
| `tag:x` / `-tag:x`         | Has / does not have tag `x`.                 |
| `prio:low\|normal\|high\|urgent` | Priority at least this level.          |
| `status:open\|done\|cancelled\|all` | Status filter.                       |
| `due:today\|week\|overdue\|none`   | Due-date filter.                      |
| `created:>=2026-04-01`     | Compares `created_at` with `>=`/`<=`/`>`/`<`/`=`. |

Terms combine with AND. There is no OR — use multiple commands.

## Configuration

- `TDX_DB` — override the database path (default: `~/.local/share/tdx/tdx.db`)
- `NO_COLOR` — disable ANSI output entirely
- `FORCE_COLOR` — force colors on even when piped to a file

## Development

```sh
pip install -e '.[dev]'
pytest -q
```

Project layout:

```
src/tdx/
├── __init__.py
├── cli.py          # argparse entry point
├── dates.py        # natural-language date parser
├── filters.py      # query DSL and predicates
├── io.py           # JSON import/export
├── models.py       # Task dataclass + Priority/Status
├── recur.py        # recurrence rules (RRULE-inspired subset)
├── render.py       # ANSI colors, CJK-aware tables
├── repo.py         # TaskRepository CRUD
├── stats.py        # heatmap + streak computation
└── storage.py      # SQLite connection + migrations
tests/              # pytest suite (57 cases)
```

## License

MIT.
