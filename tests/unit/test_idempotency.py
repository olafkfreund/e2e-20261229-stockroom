# Criterion (AC#7): same key same body returns first movement; other body conflicts.
# record_movement idempotency keys are scoped per part, and the request hash
# distinguishes bodies.

import pytest

from stockroom.db import connect, init_db
from stockroom.errors import ConflictError
from stockroom.movements import record_movement
from stockroom.schemas import MovementCreate


@pytest.fixture
def db(tmp_path):
    path = str(tmp_path / "idem.db")
    init_db(path)
    conn = connect(path)
    for sku in ("P1", "P2"):
        conn.execute("INSERT INTO parts (sku, name) VALUES (?, ?)", (sku, f"Part {sku}"))
    try:
        yield conn
    finally:
        conn.close()


def _record(db, part, qty, key, reason="receipt"):
    return record_movement(
        db, part, MovementCreate(change=qty, reason=reason), key
    )


def test_record_movement_same_key_same_body_returns_first_movement(db):
    first, created_first = _record(db, "P1", 5, "key-1")
    second, created_second = _record(db, "P1", 5, "key-1")
    assert second.id == first.id
    assert created_first is True
    assert created_second is False


def test_record_movement_same_key_different_body_conflicts(db):
    _record(db, "P1", 5, "key-1")
    with pytest.raises(ConflictError):
        _record(db, "P1", 7, "key-1")


def test_record_movement_same_key_different_parts_are_independent(db):
    a, _ = _record(db, "P1", 5, "shared-key")
    b, created = _record(db, "P2", 5, "shared-key")
    assert a.id != b.id
    assert created is True


def test_record_movement_same_key_different_reason_conflicts(db):
    _record(db, "P1", 5, "key-2", reason="receipt")
    with pytest.raises(ConflictError):
        _record(db, "P1", 5, "key-2", reason="issue")


def test_record_movement_different_keys_same_body_create_distinct_movements(db):
    a, _ = _record(db, "P1", 5, "key-a")
    b, _ = _record(db, "P1", 5, "key-b")
    assert a.id != b.id
