# Criterion (AC#11): database file created when missing; data kept on reopen.
# init_db is idempotent on an existing file, and connect creates a missing
# database file.

from stockroom.db import connect, init_db


def _table_names(conn):
    return sorted(
        r[0]
        for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name NOT LIKE 'sqlite_%'"
        ).fetchall()
    )


def test_connect_missing_file_creates_database_file(tmp_path):
    db_path = tmp_path / "stockroom.db"
    assert not db_path.exists()

    conn = connect(str(db_path))
    conn.close()

    assert db_path.exists()


def test_init_db_twice_on_existing_file_does_not_raise(tmp_path):
    db_path = tmp_path / "stockroom.db"
    init_db(str(db_path))
    init_db(str(db_path))

    assert db_path.exists()


def test_init_db_reopen_keeps_existing_tables(tmp_path):
    db_path = tmp_path / "stockroom.db"
    init_db(str(db_path))
    conn = connect(str(db_path))
    tables = _table_names(conn)
    conn.close()
    assert len(tables) >= 1

    init_db(str(db_path))
    conn2 = connect(str(db_path))
    tables_after = _table_names(conn2)
    conn2.close()

    assert tables_after == tables


def test_init_db_reopen_keeps_existing_data(tmp_path):
    db_path = tmp_path / "stockroom.db"
    init_db(str(db_path))
    conn = connect(str(db_path))
    conn.execute("INSERT INTO parts (sku, name) VALUES ('A-1', 'Widget')")
    conn.close()

    init_db(str(db_path))
    conn2 = connect(str(db_path))
    rows = conn2.execute("SELECT sku, name FROM parts").fetchall()
    conn2.close()

    assert [(r[0], r[1]) for r in rows] == [("A-1", "Widget")]
