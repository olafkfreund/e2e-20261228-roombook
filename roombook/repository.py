"""Data access layer for rooms and bookings.

Functions take a database path, open a short-lived connection via
:mod:`roombook.db`, and return plain dicts shaped like the API models. Domain
rule violations are reported with the exceptions defined here so the web layer
can map them to HTTP status codes.
"""

from __future__ import annotations

import os
import sqlite3
from collections.abc import Mapping
from typing import Any

from roombook import db
from roombook.timeutil import format_utc, parse_aware, to_us

DbPath = str | os.PathLike[str]


class NotFoundError(Exception):
    """A referenced room or booking does not exist (HTTP 404)."""


class ConflictError(Exception):
    """The request conflicts with stored data (HTTP 409)."""


class DomainValidationError(Exception):
    """The request is well-formed but breaks a domain rule (HTTP 422)."""


_ROOM_COLUMNS = "id, name, capacity"
_BOOKING_COLUMNS = "id, room_id, title, organiser, attendees, start_us, end_us"


def _room_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {"id": row["id"], "name": row["name"], "capacity": row["capacity"]}


def _booking_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "room_id": row["room_id"],
        "title": row["title"],
        "organiser": row["organiser"],
        "attendees": row["attendees"],
        "start": format_utc(row["start_us"]),
        "end": format_utc(row["end_us"]),
    }


def _field(data: Any, name: str) -> Any:
    if isinstance(data, Mapping):
        return data[name]
    return getattr(data, name)


def _instant_us(data: Any, name: str) -> int:
    """Return ``start``/``end`` as UTC microseconds.

    Prefers the pre-parsed ``start_dt``/``end_dt`` of a ``BookingCreate`` and
    falls back to parsing the ISO 8601 string.
    """
    dt = None if isinstance(data, Mapping) else getattr(data, f"{name}_dt", None)
    if dt is None:
        dt = parse_aware(_field(data, name))
    return to_us(dt)


# --------------------------------------------------------------------- rooms


def create_room(db_path: DbPath, name: str, capacity: int) -> dict[str, Any]:
    """Insert a room; names are unique ignoring case and surrounding spaces."""
    name = name.strip()
    name_key = name.casefold()
    try:
        with db.write_transaction(db_path) as conn:
            cur = conn.execute(
                "INSERT INTO rooms (name, name_key, capacity) VALUES (?, ?, ?)",
                (name, name_key, capacity),
            )
            room_id = cur.lastrowid
    except sqlite3.IntegrityError as exc:
        if "name_key" in str(exc):
            raise ConflictError("A room with this name already exists") from None
        raise
    return {"id": room_id, "name": name, "capacity": capacity}


def list_rooms(db_path: DbPath) -> list[dict[str, Any]]:
    """Return all rooms ordered by name (case-insensitive), then id."""
    with db.read_connection(db_path) as conn:
        rows = conn.execute(
            f"SELECT {_ROOM_COLUMNS} FROM rooms ORDER BY name_key, id"
        ).fetchall()
    return [_room_dict(row) for row in rows]


def get_room(db_path: DbPath, room_id: int) -> dict[str, Any]:
    """Return one room or raise :class:`NotFoundError`."""
    with db.read_connection(db_path) as conn:
        row = conn.execute(
            f"SELECT {_ROOM_COLUMNS} FROM rooms WHERE id = ?", (room_id,)
        ).fetchone()
    if row is None:
        raise NotFoundError("Room not found")
    return _room_dict(row)


# ------------------------------------------------------------------ bookings


def create_booking(db_path: DbPath, data: Any) -> dict[str, Any]:
    """Store a booking unless it breaks capacity or overlaps the same room.

    ``data`` is a ``BookingCreate`` (or a mapping with the same keys). The
    room lookup, overlap check and insert run in one ``BEGIN IMMEDIATE``
    transaction so concurrent requests cannot double-book a room.
    """
    room_id = _field(data, "room_id")
    title = _field(data, "title")
    organiser = _field(data, "organiser")
    attendees = _field(data, "attendees")
    start_us = _instant_us(data, "start")
    end_us = _instant_us(data, "end")
    if end_us <= start_us:
        raise DomainValidationError("end must be after start")

    with db.write_transaction(db_path) as conn:
        room = conn.execute(
            "SELECT capacity FROM rooms WHERE id = ?", (room_id,)
        ).fetchone()
        if room is None:
            raise NotFoundError("Room not found")
        if attendees > room["capacity"]:
            raise DomainValidationError(
                f"Attendees ({attendees}) exceed room capacity ({room['capacity']})"
            )
        clash = conn.execute(
            "SELECT 1 FROM bookings"
            " WHERE room_id = :room_id AND start_us < :end AND :start < end_us"
            " LIMIT 1",
            {"room_id": room_id, "start": start_us, "end": end_us},
        ).fetchone()
        if clash is not None:
            raise ConflictError("Room is already booked for this time")
        cur = conn.execute(
            "INSERT INTO bookings"
            " (room_id, title, organiser, attendees, start_us, end_us)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (room_id, title, organiser, attendees, start_us, end_us),
        )
        booking_id = cur.lastrowid

    return {
        "id": booking_id,
        "room_id": room_id,
        "title": title,
        "organiser": organiser,
        "attendees": attendees,
        "start": format_utc(start_us),
        "end": format_utc(end_us),
    }


def list_bookings(
    db_path: DbPath,
    room_id: int | None = None,
    day: tuple[int, int] | None = None,
) -> list[dict[str, Any]]:
    """Return bookings sorted by start, then id.

    ``room_id`` keeps one room. ``day`` is a ``(day_start_us, day_end_us)``
    window (see :func:`roombook.timeutil.parse_day`); bookings overlapping it
    are kept, including ones that began earlier.
    """
    clauses: list[str] = []
    params: list[Any] = []
    if room_id is not None:
        clauses.append("room_id = ?")
        params.append(room_id)
    if day is not None:
        day_start, day_end = day
        clauses.append("start_us < ? AND end_us > ?")
        params.extend((day_end, day_start))
    where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
    with db.read_connection(db_path) as conn:
        rows = conn.execute(
            f"SELECT {_BOOKING_COLUMNS} FROM bookings{where} ORDER BY start_us, id",
            params,
        ).fetchall()
    return [_booking_dict(row) for row in rows]


def delete_booking(db_path: DbPath, booking_id: int) -> None:
    """Permanently delete a booking or raise :class:`NotFoundError`."""
    with db.write_transaction(db_path) as conn:
        cur = conn.execute("DELETE FROM bookings WHERE id = ?", (booking_id,))
        if cur.rowcount == 0:
            raise NotFoundError("Booking not found")


# -------------------------------------------------------------- availability


def available_rooms(
    db_path: DbPath, start_us: int, end_us: int, min_capacity: int = 1
) -> list[dict[str, Any]]:
    """Rooms with enough capacity and no booking overlapping ``[start, end)``.

    Ordered smallest-fitting first: capacity, name (case-insensitive), id.
    """
    with db.read_connection(db_path) as conn:
        rows = conn.execute(
            f"SELECT {_ROOM_COLUMNS} FROM rooms r"
            " WHERE r.capacity >= :cap AND NOT EXISTS ("
            "   SELECT 1 FROM bookings b"
            "   WHERE b.room_id = r.id AND b.start_us < :end AND :start < b.end_us"
            " )"
            " ORDER BY r.capacity, r.name_key, r.id",
            {"cap": min_capacity, "start": start_us, "end": end_us},
        ).fetchall()
    return [_room_dict(row) for row in rows]
