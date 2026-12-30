# AC#5: below-zero movement rejected without side effects.
# record_movement must raise ConflictError and roll back when stock would go negative.
import pytest

from stockroom.db import connect, init_db
from stockroom.errors import ConflictError
from stockroom.inventory import create_part, get_part
from stockroom.movements import list_movements, record_movement
from stockroom.schemas import MovementCreate, PartCreate

SKU = "ABC-1"


@pytest.fixture
def conn(tmp_path):
    db_path = str(tmp_path / "stock.db")
    init_db(db_path)
    connection = connect(db_path)
    create_part(connection, PartCreate(sku=SKU, name="Widget"))
    record_movement(connection, SKU, MovementCreate(change=5, reason="initial"), None)
    yield connection
    connection.close()


def test_record_movement_below_zero_raises_conflict_error(conn):
    with pytest.raises(ConflictError):
        record_movement(conn, SKU, MovementCreate(change=-6, reason="ship"), None)


def test_record_movement_below_zero_leaves_stock_unchanged(conn):
    with pytest.raises(ConflictError):
        record_movement(conn, SKU, MovementCreate(change=-6, reason="ship"), None)
    assert get_part(conn, SKU).on_hand == 5


def test_record_movement_below_zero_records_no_movement(conn):
    before = len(list_movements(conn, SKU, 100))
    with pytest.raises(ConflictError):
        record_movement(conn, SKU, MovementCreate(change=-6, reason="ship"), None)
    assert len(list_movements(conn, SKU, 100)) == before
