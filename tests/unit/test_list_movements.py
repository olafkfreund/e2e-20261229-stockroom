# AC#8: list_movements returns movements newest first, and when a limit is
# applied the limit keeps the newest movements.

import pytest

from stockroom.db import connect, init_db
from stockroom.inventory import create_part
from stockroom.movements import list_movements, record_movement
from stockroom.schemas import MovementCreate, PartCreate


@pytest.fixture
def conn(tmp_path):
    db_path = str(tmp_path / "unit.db")
    init_db(db_path)
    connection = connect(db_path)
    yield connection
    connection.close()


@pytest.fixture
def five_movements(conn):
    create_part(conn, PartCreate(sku="SKU-1", name="Part one"))
    ids = []
    for qty in (1, 2, 3, 4, 5):
        movement, _ = record_movement(
            conn, "SKU-1", MovementCreate(change=qty, reason=f"in {qty}"), None
        )
        ids.append(movement.id)
    return ids


def test_list_movements_multiple_rows_returns_newest_first(conn, five_movements):
    result = list_movements(conn, "SKU-1", 100)
    assert [m.id for m in result] == list(reversed(five_movements))


def test_list_movements_limit_two_keeps_newest_two(conn, five_movements):
    result = list_movements(conn, "SKU-1", 2)
    assert [m.id for m in result] == [five_movements[4], five_movements[3]]


def test_list_movements_limit_two_returns_exactly_two(conn, five_movements):
    result = list_movements(conn, "SKU-1", 2)
    assert len(result) == 2
