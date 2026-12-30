# AC#3: `GET /api/parts` returns all parts as a list sorted by SKU.
# `GET /api/parts/{sku}` returns one part, and 404 for an unknown SKU.
# Unit level: inventory.list_parts is sorted by SKU; get_part raises NotFoundError for an unknown SKU.

import pytest

from stockroom import db, inventory
from stockroom.errors import NotFoundError
from stockroom.schemas import PartCreate


@pytest.fixture
def conn(tmp_path):
    path = str(tmp_path / "stockroom.db")
    db.init_db(path)
    connection = db.connect(path)
    yield connection
    connection.close()


def _create(conn, sku, name, reorder_level=0):
    return inventory.create_part(
        conn, PartCreate(sku=sku, name=name, reorder_level=reorder_level)
    )


def test_list_parts_unsorted_inserts_returns_sorted_by_sku(conn):
    for sku in ["CCC-3", "AAA-1", "BBB-2"]:
        _create(conn, sku, f"name {sku}")

    parts = inventory.list_parts(conn)

    assert [p.sku for p in parts] == ["AAA-1", "BBB-2", "CCC-3"]


def test_list_parts_empty_returns_empty_list(conn):
    assert inventory.list_parts(conn) == []


def test_get_part_existing_sku_returns_that_part(conn):
    _create(conn, "AAA-1", "Widget")

    part = inventory.get_part(conn, "AAA-1")

    assert part.sku == "AAA-1"
    assert part.name == "Widget"


def test_get_part_unknown_sku_raises_not_found(conn):
    with pytest.raises(NotFoundError):
        inventory.get_part(conn, "NOPE-9")
