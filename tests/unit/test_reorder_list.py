# Criterion (AC#9): reorder_list includes only parts whose on_hand is below
# reorder_level, and missing = reorder_level - on_hand.
# Parts at or above their reorder level are excluded.

import pytest

from stockroom import inventory
from stockroom.db import connect, init_db
from stockroom.schemas import PartCreate


@pytest.fixture
def conn(tmp_path):
    path = str(tmp_path / "stock.db")
    init_db(path)
    c = connect(path)
    yield c
    c.close()


def _add(conn, sku, level, on_hand):
    inventory.create_part(conn, PartCreate(sku=sku, name=sku, reorder_level=level))
    conn.execute("UPDATE parts SET on_hand = ? WHERE sku = ?", (on_hand, sku))


def test_reorder_list_part_below_level_included_with_missing_computed(conn):
    _add(conn, "LOW1", 10, 4)
    rows = inventory.reorder_list(conn)
    assert [(r.sku, r.missing) for r in rows] == [("LOW1", 6)]


def test_reorder_list_part_at_level_excluded(conn):
    _add(conn, "EQ1", 10, 10)
    assert inventory.reorder_list(conn) == []


def test_reorder_list_part_above_level_excluded(conn):
    _add(conn, "HI1", 10, 15)
    assert inventory.reorder_list(conn) == []


def test_reorder_list_mixed_parts_only_below_level_returned(conn):
    _add(conn, "LOW1", 10, 4)
    _add(conn, "EQ1", 10, 10)
    _add(conn, "HI1", 10, 15)
    rows = inventory.reorder_list(conn)
    assert {r.sku: r.missing for r in rows} == {"LOW1": 6}
