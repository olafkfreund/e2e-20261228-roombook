"""SQLite persistence helpers.

Every request opens its own short-lived connection. Writes are serialised by a
process-wide lock *and* ``BEGIN IMMEDIATE`` so that check-then-insert sequences
(e.g. overlap detection) are atomic even across processes sharing the file.
"""

from __future__ import annotations

import os
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager

_WRITE_LOCK = threading.Lock()

_SCHEMA = """
CREATE TABLE IF NOT EXISTS rooms (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    name_key TEXT NOT NULL UNIQUE,
    capacity INTEGER NOT NULL CHECK (capacity >= 1)
);

CREATE TABLE IF NOT EXISTS bookings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    room_id INTEGER NOT NULL REFERENCES rooms(id),
    title TEXT NOT NULL,
    organiser TEXT NOT NULL,
    attendees INTEGER NOT NULL CHECK (attendees >= 1),
    start_us INTEGER NOT NULL,
    end_us INTEGER NOT NULL,
    CHECK (end_us > start_us)
);

CREATE INDEX IF NOT EXISTS idx_bookings_room_start
    ON bookings (room_id, start_us);
"""


def connect(db_path: str | os.PathLike[str]) -> sqlite3.Connection:
    """Open a configured connection in autocommit mode (explicit transactions)."""
    conn = sqlite3.connect(
        db_path, isolation_level=None, timeout=30, check_same_thread=False
    )
    try:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 30000")
        conn.execute("PRAGMA journal_mode = WAL")
    except BaseException:
        conn.close()
        raise
    return conn


def init_db(db_path: str | os.PathLike[str]) -> None:
    """Create the database file (and parent directory) and schema if missing.

    Safe to call repeatedly.
    """
    parent = os.path.dirname(os.fspath(db_path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with _WRITE_LOCK:
        conn = connect(db_path)
        try:
            conn.executescript(_SCHEMA)
        finally:
            conn.close()


@contextmanager
def write_transaction(db_path: str | os.PathLike[str]) -> Iterator[sqlite3.Connection]:
    """Yield a connection inside ``BEGIN IMMEDIATE``; commit or roll back."""
    with _WRITE_LOCK:
        conn = connect(db_path)
        try:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
            except BaseException:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
            conn.execute("COMMIT")
        finally:
            conn.close()


@contextmanager
def read_connection(db_path: str | os.PathLike[str]) -> Iterator[sqlite3.Connection]:
    """Yield a connection for reads and always close it."""
    conn = connect(db_path)
    try:
        yield conn
    finally:
        conn.close()
