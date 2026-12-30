# Criterion (AC#10): import_csv takes CSV text with header sku,name,reorder_level;
# creates new parts, updates name and reorder level of existing ones and returns
# {"created": int, "updated": int}. When any row is not valid, the error names the
# line number of the first bad row (the header is line 1), and nothing is stored.
import pytest

from stockroom.db import connect, init_db
from stockroom.errors import ImportValidationError
from stockroom.inventory import import_csv, list_parts


@pytest.fixture
def store(tmp_path):
    path = str(tmp_path / "stock.db")
    init_db(path)
    conn = connect(path)
    yield conn
    conn.close()


def _count_parts(store):
    return len(list_parts(store))


def _counts(result):
    return {"created": result.created, "updated": result.updated}


def test_import_csv_valid_rows_returns_created_and_updated_counts(store):
    text = "sku,name,reorder_level\nA1,Bolt,5\nA2,Nut,3\n"
    result = import_csv(store, text)
    assert _counts(result) == {"created": 2, "updated": 0}


def test_import_csv_existing_part_counts_as_updated(store):
    import_csv(store, "sku,name,reorder_level\nA1,Bolt,5\n")
    result = import_csv(store, "sku,name,reorder_level\nA1,Bolt2,7\nA2,Nut,3\n")
    assert _counts(result) == {"created": 1, "updated": 1}


def test_import_csv_bad_row_reports_line_number_with_header_as_line_1(store):
    text = "sku,name,reorder_level\nA1,Bolt,5\nA2,Nut,notanumber\nA3,Washer,-1\n"
    with pytest.raises(ImportValidationError) as exc:
        import_csv(store, text)
    assert "3" in str(exc.value)
    assert "4" not in str(exc.value)


def test_import_csv_bad_row_stores_nothing(store):
    text = "sku,name,reorder_level\nA1,Bolt,5\nA2,Nut,notanumber\n"
    before = _count_parts(store)
    with pytest.raises(ImportValidationError):
        import_csv(store, text)
    assert _count_parts(store) == before
