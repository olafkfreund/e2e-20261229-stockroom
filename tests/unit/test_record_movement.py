# Criterion (AC#4): a movement changes on_hand; an unknown SKU raises NotFoundError (404).
# record_movement writes the movement with its balance and updates the part's on_hand.
import pytest

from stockroom.db import connect, init_db
from stockroom.errors import NotFoundError
from stockroom.movements import record_movement
from stockroom.schemas import MovementCreate


@pytest.fixture
def conn(tmp_path):
    db_path = str(tmp_path / "stockroom.db")
    init_db(db_path)
    connection = connect(db_path)
    yield connection
    connection.close()


def _make_part(conn, sku="AB-1", on_hand=0):
    conn.execute(
        "INSERT INTO parts (sku, name, on_hand, reorder_level) VALUES (?, ?, ?, ?)",
        (sku, "Bolt", on_hand, 0),
    )


def _on_hand(conn, sku):
    return conn.execute("SELECT on_hand FROM parts WHERE sku = ?", (sku,)).fetchone()[0]


def test_record_movement_positive_change_updates_on_hand(conn):
    _make_part(conn)
    record_movement(conn, "AB-1", MovementCreate(change=5, reason="delivery"), None)
    assert _on_hand(conn, "AB-1") == 5


def test_record_movement_returns_movement_with_balance(conn):
    _make_part(conn)
    record_movement(conn, "AB-1", MovementCreate(change=10, reason="delivery"), None)
    movement, created = record_movement(
        conn, "AB-1", MovementCreate(change=-3, reason="sold"), None
    )
    assert created is True
    assert movement.change == -3
    assert movement.reason == "sold"
    assert movement.sku == "AB-1"
    assert movement.balance == 7


def test_record_movement_negative_change_reduces_on_hand(conn):
    _make_part(conn, on_hand=10)
    record_movement(conn, "AB-1", MovementCreate(change=-4, reason="sold"), None)
    assert _on_hand(conn, "AB-1") == 6


def test_record_movement_unknown_sku_raises_not_found(conn):
    with pytest.raises(NotFoundError):
        record_movement(conn, "NOPE", MovementCreate(change=1, reason="delivery"), None)
