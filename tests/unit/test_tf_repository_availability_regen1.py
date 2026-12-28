# Criterion (AC#8): repository.available_rooms returns the rooms that are free
# for the whole period and have at least that capacity, sorted by capacity and
# then name. Rooms with a partially overlapping booking are excluded, rooms
# whose booking only touches the period are included, and ties in capacity
# are ordered by name ignoring case.
from datetime import datetime, timezone

import pytest

from roombook import repository
from roombook.db import init_db
from roombook.timeutil import format_utc, to_us


def _dt(hour, minute=0, day=1):
    return datetime(2027, 3, day, hour, minute, tzinfo=timezone.utc)


@pytest.fixture
def conn(tmp_path):
    # repository functions take a database path and open their own connections
    db_path = tmp_path / "roombook.db"
    init_db(db_path)
    return db_path


def _get(obj, key):
    return obj[key] if isinstance(obj, dict) else getattr(obj, key)


def _room(conn, name, capacity):
    room = repository.create_room(conn, name, capacity)
    return _get(room, "id")


def _book(conn, room_id, start, end, attendees=1):
    return repository.create_booking(
        conn,
        {
            "room_id": room_id,
            "title": "Standup",
            "organiser": "Alice",
            "attendees": attendees,
            "start": format_utc(start),
            "end": format_utc(end),
        },
    )


def _names(rooms):
    return [_get(r, "name") for r in rooms]


def _records(rooms):
    return [(_get(r, "id"), _get(r, "name"), _get(r, "capacity")) for r in rooms]


def _available(conn, start, end, capacity=1):
    return list(
        repository.available_rooms(conn, to_us(start), to_us(end), capacity)
    )


def test_available_rooms_no_bookings_returns_all_rooms_with_full_fields(conn):
    alpha = _room(conn, "Alpha", 4)
    beta = _room(conn, "Beta", 6)

    result = _available(conn, _dt(9), _dt(10))

    assert _records(result) == [(alpha, "Alpha", 4), (beta, "Beta", 6)]


def test_available_rooms_returned_capacity_matches_created_capacity(conn):
    _room(conn, "Four", 4)
    _room(conn, "Five", 5)

    result = _available(conn, _dt(9), _dt(10))

    assert [(_get(r, "name"), _get(r, "capacity")) for r in result] == [
        ("Four", 4),
        ("Five", 5),
    ]


@pytest.mark.parametrize(
    "booking_start,booking_end",
    [
        (_dt(8, 30), _dt(9, 30)),  # overlaps the beginning
        (_dt(9, 30), _dt(10, 30)),  # overlaps the end
        (_dt(9, 15), _dt(9, 45)),  # inside the period
        (_dt(8), _dt(11)),  # covers the whole period
        (_dt(9), _dt(10)),  # exactly the same period
        (_dt(8), _dt(9, 1)),  # overlaps by one minute at the start
        (_dt(9, 59), _dt(11)),  # overlaps by one minute at the end
    ],
    ids=[
        "overlap-start",
        "overlap-end",
        "inside",
        "covers",
        "identical",
        "one-minute-start",
        "one-minute-end",
    ],
)
def test_available_rooms_overlapping_booking_excludes_room(
    conn, booking_start, booking_end
):
    busy = _room(conn, "Busy", 4)
    free = _room(conn, "Free", 4)
    _book(conn, busy, booking_start, booking_end)

    result = _available(conn, _dt(9), _dt(10))

    assert _records(result) == [(free, "Free", 4)]


@pytest.mark.parametrize(
    "booking_start,booking_end",
    [
        (_dt(8), _dt(9)),  # ends exactly when the period starts
        (_dt(10), _dt(11)),  # starts exactly when the period ends
    ],
    ids=["ends-at-start", "starts-at-end"],
)
def test_available_rooms_touching_booking_includes_room(
    conn, booking_start, booking_end
):
    touching = _room(conn, "Touching", 4)
    _book(conn, touching, booking_start, booking_end)

    result = _available(conn, _dt(9), _dt(10))

    assert _records(result) == [(touching, "Touching", 4)]


def test_available_rooms_booking_on_other_day_includes_room(conn):
    room = _room(conn, "Elsewhere", 4)
    _book(conn, room, _dt(9, day=2), _dt(10, day=2))

    result = _available(conn, _dt(9), _dt(10))

    assert _records(result) == [(room, "Elsewhere", 4)]


def test_available_rooms_booking_in_other_room_does_not_exclude(conn):
    other = _room(conn, "Other", 4)
    target = _room(conn, "Target", 5)
    _book(conn, other, _dt(9), _dt(10))

    result = _available(conn, _dt(9), _dt(10))

    assert _records(result) == [(target, "Target", 5)]


def test_available_rooms_capacity_filter_keeps_rooms_with_at_least_capacity(conn):
    _room(conn, "Small", 3)
    _room(conn, "Exact", 5)
    _room(conn, "Large", 8)

    result = _available(conn, _dt(9), _dt(10), capacity=5)

    assert _names(result) == ["Exact", "Large"]


@pytest.mark.parametrize(
    "capacity,expected",
    [
        (3, ["Four", "Five"]),
        (4, ["Four", "Five"]),
        (5, ["Five"]),
        (6, []),
    ],
    ids=["below-four", "exactly-four", "exactly-five", "above-five"],
)
def test_available_rooms_capacity_boundary(conn, capacity, expected):
    _room(conn, "Four", 4)
    _room(conn, "Five", 5)

    result = _available(conn, _dt(9), _dt(10), capacity=capacity)

    assert _names(result) == expected


def test_available_rooms_capacity_above_all_rooms_returns_empty(conn):
    _room(conn, "Small", 3)
    _room(conn, "Large", 8)

    result = _available(conn, _dt(9), _dt(10), capacity=9)

    assert result == []


def test_available_rooms_sorted_by_capacity_then_case_insensitive_name(conn):
    _room(conn, "zeta", 4)
    _room(conn, "Big", 10)
    _room(conn, "Alpha", 4)
    _room(conn, "beta", 4)
    _room(conn, "Tiny", 2)

    result = _available(conn, _dt(9), _dt(10))

    assert [(_get(r, "name"), _get(r, "capacity")) for r in result] == [
        ("Tiny", 2),
        ("Alpha", 4),
        ("beta", 4),
        ("zeta", 4),
        ("Big", 10),
    ]


def test_available_rooms_sorted_by_capacity_not_name_or_insertion(conn):
    _room(conn, "Aardvark", 5)
    _room(conn, "Zulu", 4)

    result = _available(conn, _dt(9), _dt(10))

    assert _names(result) == ["Zulu", "Aardvark"]


def test_available_rooms_capacity_sorted_numerically_not_lexically(conn):
    _room(conn, "Ten", 10)
    _room(conn, "Four", 4)
    _room(conn, "Nine", 9)

    result = _available(conn, _dt(9), _dt(10))

    assert _names(result) == ["Four", "Nine", "Ten"]


def test_available_rooms_capacity_one_includes_room_of_capacity_one(conn):
    booth = _room(conn, "Booth", 1)

    result = _available(conn, _dt(9), _dt(10), capacity=1)

    assert _records(result) == [(booth, "Booth", 1)]


def test_available_rooms_combined_filters_and_ordering(conn):
    busy = _room(conn, "Busy", 6)
    touching = _room(conn, "touching", 6)
    annex = _room(conn, "Annex", 6)
    _room(conn, "Small", 2)
    hall = _room(conn, "Hall", 20)
    _book(conn, busy, _dt(9, 30), _dt(10, 30), attendees=2)
    _book(conn, touching, _dt(10), _dt(11), attendees=2)

    result = _available(conn, _dt(9), _dt(10), capacity=3)

    assert _records(result) == [
        (annex, "Annex", 6),
        (touching, "touching", 6),
        (hall, "Hall", 20),
    ]
