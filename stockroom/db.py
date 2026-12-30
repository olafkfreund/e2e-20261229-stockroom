"""SQLite storage layer: connections, schema, transactions and timestamps."""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Iterator

SCHEMA = """
CREATE TABLE IF NOT EXISTS parts (
    sku TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    on_hand INTEGER NOT NULL DEFAULT 0 CHECK (on_hand >= 0),
    reorder_level INTEGER NOT NULL DEFAULT 0 CHECK (reorder_level >= 0)
);

CREATE TABLE IF NOT EXISTS movements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sku TEXT NOT NULL REFERENCES parts(sku),
    change INTEGER NOT NULL CHECK (change != 0),
    reason TEXT NOT NULL,
    balance INTEGER NOT NULL CHECK (balance >= 0),
    at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_movements_sku_id ON movements (sku, id);

CREATE TABLE IF NOT EXISTS idempotency_keys (
    sku TEXT NOT NULL,
    key TEXT NOT NULL,
    request_hash TEXT NOT NULL,
    movement_id INTEGER NOT NULL REFERENCES movements(id),
    PRIMARY KEY (sku, key)
);
"""


def connect(db_path: str) -> sqlite3.Connection:
    """Open a connection in autocommit mode with WAL and foreign keys enabled."""
    conn = sqlite3.connect(
        db_path,
        timeout=30,
        isolation_level=None,
        check_same_thread=False,
    )
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 30000")
        conn.execute("PRAGMA journal_mode = WAL")
    except Exception:
        conn.close()
        raise
    return conn


def init_db(db_path: str) -> None:
    """Create the parent directory (if needed) and all tables. Idempotent."""
    parent = os.path.dirname(os.path.abspath(db_path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    conn = connect(db_path)
    try:
        with transaction(conn):
            for statement in SCHEMA.split(";"):
                if statement.strip():
                    conn.execute(statement)
    finally:
        conn.close()


@contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """Run a block inside BEGIN IMMEDIATE; commit on success, roll back on error."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    else:
        conn.execute("COMMIT")


def utc_now() -> str:
    """Current UTC time as an ISO-8601 string with second precision, e.g. 2024-01-01T00:00:00Z."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
