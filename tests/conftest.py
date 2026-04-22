"""Shared pytest fixtures."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

# Make src/ importable without installing the package.
ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from tdx.repo import TaskRepository  # noqa: E402
from tdx.storage import connect  # noqa: E402


@pytest.fixture
def tmp_db(tmp_path):
    return str(tmp_path / "tdx.db")


@pytest.fixture
def conn(tmp_db):
    c = connect(tmp_db)
    try:
        yield c
    finally:
        c.close()


@pytest.fixture
def repo(conn):
    return TaskRepository(conn)
