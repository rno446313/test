"""Tests for ANSI-safe rendering helpers."""
from __future__ import annotations

import io
from datetime import datetime, timedelta, timezone

import pytest

from tdx.render import display_width, format_due, render_table, style


def test_display_width_counts_cjk_as_2():
    assert display_width("abc") == 3
    assert display_width("你好") == 4
    assert display_width("hi 世界") == 7


def test_style_noop_when_not_a_tty():
    # A BytesIO-ish stream is not a tty; style should pass text through.
    stream = io.StringIO()
    assert style("hello", "\x1b[31m", stream=stream) == "hello"


def test_format_due_relative():
    now = datetime(2026, 4, 22, 12, 0, tzinfo=timezone.utc)
    assert format_due(now, now=now) == "now"
    assert format_due(now + timedelta(minutes=-30), now=now) == "-30m"
    assert format_due(now + timedelta(hours=5), now=now) == "+5h"
    assert format_due(now + timedelta(days=-3), now=now) == "-3d"
    # >= 30 days switches to absolute ISO-ish date
    far = format_due(now + timedelta(days=60), now=now)
    assert far.startswith("2026-")


def test_render_table_aligns_cjk():
    stream = io.StringIO()
    out = render_table(["a", "b"], [["你好", "x"], ["hi", "yy"]], stream=stream)
    lines = out.splitlines()
    # Every table row line should be the same visual width.
    from tdx.render import display_width as dw
    widths = {dw(line) for line in lines}
    assert len(widths) == 1
