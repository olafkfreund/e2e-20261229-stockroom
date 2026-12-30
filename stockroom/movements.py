"""Stock movements: recording changes (with idempotency) and listing history."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
from typing import List, Optional, Tuple

from .db import transaction, utc_now
from .errors import ConflictError, NotFoundError
from .schemas import Movement, MovementCreate, normalize_sku

_MAX_INT = 2**63 - 1  # largest value SQLite can store in an INTEGER column

# Serializes writers inside this process; BEGIN IMMEDIATE covers other processes.
_write_lock = threading.Lock()

_MOVEMENT_COLUMNS = "id, sku, change, reason, balance, at"


def _row_to_movement(row: sqlite3.Row) -> Movement:
    return Movement(
        id=row["id"],
        sku=row["sku"],
        change=row["change"],
        reason=row["reason"],
        balance=row["balance"],
        at=row["at"],
    )


def _normalize_or_404(sku: str) -> str:
    normalized = normalize_sku(sku)
    if normalized is None:
        raise NotFoundError(f"Part {sku} not found")
    return normalized


def _request_hash(data: MovementCreate) -> str:
    payload = json.dumps({"change": data.change, "reason": data.reason}, sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def record_movement(
    conn: sqlite3.Connection,
    sku: str,
    data: MovementCreate,
    idempotency_key: Optional[str],
) -> Tuple[Movement, bool]:
    """Apply a stock change atomically.

    Returns (movement, created). created is False when an earlier request with
    the same Idempotency-Key and the same body is replayed.
    """
    normalized = _normalize_or_404(sku)
    request_hash = _request_hash(data)

    with _write_lock, transaction(conn):
        part = conn.execute(
            "SELECT on_hand FROM parts WHERE sku = ?", (normalized,)
        ).fetchone()
        if part is None:
            raise NotFoundError(f"Part {normalized} not found")

        if idempotency_key is not None:
            stored = conn.execute(
                "SELECT request_hash, movement_id FROM idempotency_keys "
                "WHERE sku = ? AND key = ?",
                (normalized, idempotency_key),
            ).fetchone()
            if stored is not None:
                if stored["request_hash"] != request_hash:
                    raise ConflictError("Idempotency-Key reused with a different request")
                row = conn.execute(
                    f"SELECT {_MOVEMENT_COLUMNS} FROM movements WHERE id = ?",
                    (stored["movement_id"],),
                ).fetchone()
                return _row_to_movement(row), False

        on_hand = part["on_hand"]
        new_balance = on_hand + data.change
        if new_balance < 0:
            raise ConflictError(
                f"Insufficient stock: {normalized} has {on_hand} on hand, "
                f"cannot apply change {data.change}"
            )
        if new_balance > _MAX_INT:
            raise ConflictError(
                f"Stock limit exceeded: {normalized} has {on_hand} on hand, "
                f"cannot apply change {data.change}"
            )

        at = utc_now()
        conn.execute(
            "UPDATE parts SET on_hand = ? WHERE sku = ?", (new_balance, normalized)
        )
        cursor = conn.execute(
            "INSERT INTO movements (sku, change, reason, balance, at) VALUES (?, ?, ?, ?, ?)",
            (normalized, data.change, data.reason, new_balance, at),
        )
        movement_id = cursor.lastrowid
        if idempotency_key is not None:
            conn.execute(
                "INSERT INTO idempotency_keys (sku, key, request_hash, movement_id) "
                "VALUES (?, ?, ?, ?)",
                (normalized, idempotency_key, request_hash, movement_id),
            )

    movement = Movement(
        id=movement_id,
        sku=normalized,
        change=data.change,
        reason=data.reason,
        balance=new_balance,
        at=at,
    )
    return movement, True


def list_movements(conn: sqlite3.Connection, sku: str, limit: int) -> List[Movement]:
    """Return the part's movements, newest first."""
    normalized = _normalize_or_404(sku)
    exists = conn.execute("SELECT 1 FROM parts WHERE sku = ?", (normalized,)).fetchone()
    if exists is None:
        raise NotFoundError(f"Part {normalized} not found")
    rows = conn.execute(
        f"SELECT {_MOVEMENT_COLUMNS} FROM movements WHERE sku = ? ORDER BY id DESC LIMIT ?",
        (normalized, limit),
    ).fetchall()
    return [_row_to_movement(r) for r in rows]
