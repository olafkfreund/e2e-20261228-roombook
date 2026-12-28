# Criterion (AC#9 + spec Technology): "The database file is created when it is
# missing." Rooms and bookings are still there after the app is stopped and
# started again with the same database file — so init_db must create the file
# (and its parent directory) when missing and be safe to call repeatedly
# without losing data.
import sqlite3

from roombook.db import init_db


def _table_names(path):
    conn = sqlite3.connect(str(path))
    try:
        rows = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name NOT LIKE 'sqlite_%'"
        ).fetchall()
    finally:
        conn.close()
    return sorted(r[0] for r in rows)


def test_init_db_missing_file_creates_file(tmp_path):
    db_path = tmp_path / "roombook.db"
    assert not db_path.exists()

    init_db(str(db_path))

    assert db_path.is_file()


def test_init_db_missing_parent_directory_creates_directory_and_file(tmp_path):
    db_path = tmp_path / "nested" / "deeper" / "roombook.db"
    assert not db_path.parent.exists()

    init_db(str(db_path))

    assert db_path.parent.is_dir()
    assert db_path.is_file()


def test_init_db_creates_schema_tables(tmp_path):
    db_path = tmp_path / "roombook.db"

    init_db(str(db_path))

    assert len(_table_names(db_path)) >= 1


def test_init_db_called_twice_does_not_raise_and_keeps_schema(tmp_path):
    db_path = tmp_path / "roombook.db"

    init_db(str(db_path))
    tables_first = _table_names(db_path)
    init_db(str(db_path))
    tables_second = _table_names(db_path)

    assert tables_second == tables_first


def test_init_db_called_again_preserves_existing_rows(tmp_path):
    db_path = tmp_path / "roombook.db"
    init_db(str(db_path))

    tables = _table_names(db_path)
    conn = sqlite3.connect(str(db_path))
    try:
        counts_before = {
            t: conn.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
            for t in tables
        }
        conn.execute("CREATE TABLE tf_marker (value TEXT)")
        conn.execute("INSERT INTO tf_marker (value) VALUES ('keep-me')")
        conn.commit()
    finally:
        conn.close()

    init_db(str(db_path))
    init_db(str(db_path))

    conn = sqlite3.connect(str(db_path))
    try:
        marker = conn.execute("SELECT value FROM tf_marker").fetchall()
        counts_after = {
            t: conn.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
            for t in tables
        }
    finally:
        conn.close()

    assert marker == [("keep-me",)]
    assert counts_after == counts_before


def test_init_db_existing_file_size_not_truncated(tmp_path):
    db_path = tmp_path / "roombook.db"
    init_db(str(db_path))
    size_before = db_path.stat().st_size

    init_db(str(db_path))

    assert db_path.stat().st_size >= size_before
    assert size_before > 0
