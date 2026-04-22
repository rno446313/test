"""Natural language date parser.

Supports expressions like::

    today
    tomorrow
    yesterday
    tonight                   # today at 20:00 local
    next monday
    last friday
    in 3 days
    in 2 weeks
    in 1 hour 30 minutes
    5pm
    tomorrow 5pm
    next fri 09:30
    2026-05-01
    2026-05-01 14:00

Returns a timezone-aware :class:`datetime` in the local zone. The parser
is deliberately strict: unknown input raises :class:`ValueError` rather
than silently returning a wrong date.
"""
from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta, timezone
from typing import Callable


WEEKDAYS = {
    "mon": 0, "monday": 0,
    "tue": 1, "tues": 1, "tuesday": 1,
    "wed": 2, "weds": 2, "wednesday": 2,
    "thu": 3, "thur": 3, "thurs": 3, "thursday": 3,
    "fri": 4, "friday": 4,
    "sat": 5, "saturday": 5,
    "sun": 6, "sunday": 6,
}

UNIT_SECONDS = {
    "minute": 60, "minutes": 60, "min": 60, "mins": 60, "m": 60,
    "hour": 3600, "hours": 3600, "hr": 3600, "hrs": 3600, "h": 3600,
    "day": 86400, "days": 86400, "d": 86400,
    "week": 604800, "weeks": 604800, "w": 604800,
}


def _local_tz() -> timezone:
    # datetime.now() with no tz gives local time; astimezone() on a naive
    # local dt attaches the local tzinfo.
    return datetime.now().astimezone().tzinfo  # type: ignore[return-value]


def _combine(d: date, t: time | None, tz) -> datetime:
    return datetime.combine(d, t or time(9, 0), tzinfo=tz)


def parse(expr: str, *, now: datetime | None = None) -> datetime:
    """Parse a natural-language date expression.

    ``now`` may be injected for deterministic testing; defaults to the
    current local time with tzinfo attached.
    """
    if not expr or not expr.strip():
        raise ValueError("empty date expression")
    raw = expr.strip().lower()

    ref = now or datetime.now().astimezone()
    tz = ref.tzinfo

    # Try ISO first — it's unambiguous.
    iso = _try_iso(raw, tz)
    if iso is not None:
        return iso

    # Split into date-part and optional time-part. We try a few tokenisations
    # by scanning for a trailing time like "5pm" or "14:30".
    date_part, time_part = _split_time(raw)
    t = _parse_time(time_part) if time_part else None

    # Dispatch date-part handlers in order.
    handlers: list[Callable[[str, datetime], datetime | None]] = [
        _handle_today,
        _handle_tonight,
        _handle_weekday,
        _handle_in_duration,
        _handle_ymd_slash,
        _handle_md,
    ]
    for h in handlers:
        result = h(date_part, ref)
        if result is not None:
            return _combine(result.date(), t, tz) if t else result

    # If the whole expression is just a time (e.g. "5pm"), assume today/next.
    if not date_part and t:
        candidate = _combine(ref.date(), t, tz)
        if candidate <= ref:
            candidate = candidate + timedelta(days=1)
        return candidate

    raise ValueError(f"could not parse date: {expr!r}")


# --- helpers ---------------------------------------------------------------

_TIME_RE = re.compile(
    r"""(?ix)
    (?:\s|^)(
        \d{1,2}:\d{2}(?::\d{2})?(?:\s*[ap]m)?    # 14:30, 14:30:00, 2:30pm
      | \d{1,2}\s*[ap]m                          # 5pm, 5 pm
    )\s*$
    """
)


def _split_time(raw: str) -> tuple[str, str | None]:
    m = _TIME_RE.search(raw)
    if not m:
        return raw.strip(), None
    time_token = m.group(1).strip()
    date_part = raw[: m.start()].strip()
    return date_part, time_token


def _parse_time(token: str) -> time:
    token = token.lower().replace(" ", "")
    ampm = None
    if token.endswith("am") or token.endswith("pm"):
        ampm = token[-2:]
        token = token[:-2]
    if ":" in token:
        parts = token.split(":")
        hh = int(parts[0])
        mm = int(parts[1])
        ss = int(parts[2]) if len(parts) > 2 else 0
    else:
        hh = int(token)
        mm = 0
        ss = 0
    if ampm == "pm" and hh < 12:
        hh += 12
    elif ampm == "am" and hh == 12:
        hh = 0
    if not (0 <= hh < 24 and 0 <= mm < 60 and 0 <= ss < 60):
        raise ValueError(f"invalid time: {token!r}")
    return time(hh, mm, ss)


def _try_iso(raw: str, tz) -> datetime | None:
    # Accept YYYY-MM-DD and YYYY-MM-DD[ T]HH:MM[:SS]
    m = re.fullmatch(
        r"(\d{4})-(\d{2})-(\d{2})(?:[ t](\d{1,2}):(\d{2})(?::(\d{2}))?)?", raw
    )
    if not m:
        return None
    y, mo, d, hh, mm, ss = m.groups()
    if hh is None:
        return datetime(int(y), int(mo), int(d), 9, 0, tzinfo=tz)
    return datetime(
        int(y), int(mo), int(d),
        int(hh), int(mm), int(ss or 0),
        tzinfo=tz,
    )


def _handle_today(raw: str, ref: datetime) -> datetime | None:
    if raw in ("", "today"):
        return ref.replace(hour=9, minute=0, second=0, microsecond=0)
    if raw == "tomorrow" or raw == "tmr":
        d = ref + timedelta(days=1)
        return d.replace(hour=9, minute=0, second=0, microsecond=0)
    if raw == "yesterday":
        d = ref - timedelta(days=1)
        return d.replace(hour=9, minute=0, second=0, microsecond=0)
    return None


def _handle_tonight(raw: str, ref: datetime) -> datetime | None:
    if raw == "tonight":
        return ref.replace(hour=20, minute=0, second=0, microsecond=0)
    return None


def _handle_weekday(raw: str, ref: datetime) -> datetime | None:
    m = re.fullmatch(r"(?:(next|last|this)\s+)?([a-z]+)", raw)
    if not m:
        return None
    qualifier, name = m.groups()
    if name not in WEEKDAYS:
        return None
    target = WEEKDAYS[name]
    today = ref.date()
    delta = (target - today.weekday()) % 7
    if qualifier == "next":
        delta = delta or 7
    elif qualifier == "last":
        delta = -((today.weekday() - target) % 7 or 7)
    else:  # "this" or bare
        if delta == 0:
            delta = 7  # bare weekday usually means upcoming, not today
    d = today + timedelta(days=delta)
    return datetime.combine(d, time(9, 0), tzinfo=ref.tzinfo)


_IN_RE = re.compile(
    r"""(?x)
    ^in\s+
    (?:(\d+)\s*(minutes?|mins?|m|hours?|hrs?|hr|h|days?|d|weeks?|w)\s*)+
    $
    """
)


def _handle_in_duration(raw: str, ref: datetime) -> datetime | None:
    if not raw.startswith("in "):
        return None
    body = raw[3:].strip()
    total = 0
    for m in re.finditer(r"(\d+)\s*([a-z]+)", body):
        n = int(m.group(1))
        unit = m.group(2)
        if unit not in UNIT_SECONDS:
            return None
        total += n * UNIT_SECONDS[unit]
    if total == 0:
        return None
    # Check we consumed the whole string
    collapsed = re.sub(r"\s+", " ", body).strip()
    reconstructed = re.sub(r"\s+", " ", " ".join(m.group(0) for m in re.finditer(r"\d+\s*[a-z]+", body)))
    if collapsed != reconstructed:
        return None
    return ref + timedelta(seconds=total)


def _handle_ymd_slash(raw: str, ref: datetime) -> datetime | None:
    m = re.fullmatch(r"(\d{4})/(\d{1,2})/(\d{1,2})", raw)
    if not m:
        return None
    y, mo, d = (int(x) for x in m.groups())
    return datetime(y, mo, d, 9, 0, tzinfo=ref.tzinfo)


def _handle_md(raw: str, ref: datetime) -> datetime | None:
    # "5/1" or "05-01" — infer year as current, roll forward if past.
    m = re.fullmatch(r"(\d{1,2})[/-](\d{1,2})", raw)
    if not m:
        return None
    mo, d = int(m.group(1)), int(m.group(2))
    year = ref.year
    try:
        candidate = datetime(year, mo, d, 9, 0, tzinfo=ref.tzinfo)
    except ValueError:
        return None
    if candidate.date() < ref.date():
        candidate = candidate.replace(year=year + 1)
    return candidate
