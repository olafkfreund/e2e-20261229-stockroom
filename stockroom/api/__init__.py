"""HTTP API package: shared dependencies for the routers."""

from __future__ import annotations

import sqlite3
from typing import Iterator

from fastapi import Request

from .. import db


def get_conn(request: Request) -> Iterator[sqlite3.Connection]:
    """Open a SQLite connection for one request and close it afterwards."""
    conn = db.connect(request.app.state.db_path)
    try:
        yield conn
    finally:
        conn.close()


__all__ = ["get_conn"]
