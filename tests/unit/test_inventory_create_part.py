# Criterion (AC#2): SKU stored upper case; duplicate ignoring case returns 409
# (inventory.create_part raises ConflictError for a duplicate SKU ignoring case).
import pytest

from stockroom.db import connect, init_db
from stockroom.errors import ConflictError
from stockroom.inventory import create_part
from stockroom.schemas import PartCreate


@pytest.fixture
def conn(tmp_path):
    db_path = str(tmp_path / "stockroom.db")
    init_db(db_path)
    connection = connect(db_path)
    yield connection
    connection.close()


def test_create_part_lowercase_sku_stored_upper_case(conn):
    part = create_part(conn, PartCreate(sku="abc-123", name="Widget"))
    assert part.sku == "ABC-123"


def test_create_part_duplicate_sku_ignoring_case_raises_conflict(conn):
    create_part(conn, PartCreate(sku="dup-001", name="First"))
    with pytest.raises(ConflictError):
        create_part(conn, PartCreate(sku="DUP-001", name="Second"))


def test_create_part_duplicate_sku_mixed_case_raises_conflict(conn):
    create_part(conn, PartCreate(sku="MiX-777", name="First"))
    with pytest.raises(ConflictError):
        create_part(conn, PartCreate(sku="mix-777", name="Second"))
