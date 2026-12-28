# Criterion (AC#4): A booking that overlaps another booking of the same room
# returns 409 and is not stored; a booking that starts exactly when another ends
# is allowed (touching); the same time in another room is allowed. Times are
# compared as instants, also when their time zones differ.
#
# Unit-level: repository.create_booking raises ConflictError on overlap,
# accepts touching intervals and other rooms, and leaves no row behind on
# conflict.
from datetime import datetime, timedelta, timezone

import pytest

from roombook import db, repository
from roombook.repository import ConflictError

UTC = timezone.utc


def _dt(hour, minute=0, tz=UTC):
    return datetime(2027, 3, 1, hour, minute, tzinfo=tz)


@pytest.fixture
def repo(tmp_path):
    db_path = str(tmp_path / "roombook.db")
    db.init_db(db_path)
    return db_path


@pytest.fixture
def room_a(repo):
    return repository.create_room(repo, "Room A", 10)


@pytest.fixture
def room_b(repo):
    return repository.create_room(repo, "Room B", 10)


def _rid(room):
    return room["id"]


def _book(repo, room, start, end, title="Meeting"):
    return repository.create_booking(
        repo,
        {
            "room_id": _rid(room),
            "title": title,
            "organiser": "Alice",
            "attendees": 2,
            "start": start.isoformat(),
            "end": end.isoformat(),
        },
    )


def _bookings_for(repo, room):
    return repository.list_bookings(repo, room_id=_rid(room))


@pytest.mark.parametrize(
    "start,end",
    [
        (_dt(9), _dt(10)),
        (_dt(9, 30), _dt(10, 30)),
        (_dt(8, 30), _dt(9, 30)),
        (_dt(9, 15), _dt(9, 45)),
        (_dt(8), _dt(11)),
    ],
    ids=["identical", "overlaps-end", "overlaps-start", "inside", "encloses"],
)
def test_create_booking_overlapping_same_room_raises_conflict(repo, room_a, start, end):
    _book(repo, room_a, _dt(9), _dt(10))
    with pytest.raises(ConflictError):
        _book(repo, room_a, start, end, title="Clash")


def test_create_booking_conflict_leaves_no_row_behind(repo, room_a):
    _book(repo, room_a, _dt(9), _dt(10))
    with pytest.raises(ConflictError):
        _book(repo, room_a, _dt(9, 30), _dt(10, 30), title="Clash")
    bookings = _bookings_for(repo, room_a)
    assert len(bookings) == 1


def test_create_booking_starting_exactly_when_other_ends_is_allowed(repo, room_a):
    _book(repo, room_a, _dt(9), _dt(10))
    _book(repo, room_a, _dt(10), _dt(11), title="Next")
    assert len(_bookings_for(repo, room_a)) == 2


def test_create_booking_ending_exactly_when_other_starts_is_allowed(repo, room_a):
    _book(repo, room_a, _dt(10), _dt(11))
    _book(repo, room_a, _dt(9), _dt(10), title="Before")
    assert len(_bookings_for(repo, room_a)) == 2


def test_create_booking_same_time_other_room_is_allowed(repo, room_a, room_b):
    _book(repo, room_a, _dt(9), _dt(10))
    _book(repo, room_b, _dt(9), _dt(10), title="Other room")
    assert len(_bookings_for(repo, room_b)) == 1


def test_create_booking_overlap_across_time_zones_raises_conflict(repo, room_a):
    _book(repo, room_a, _dt(9), _dt(10))
    plus_one = timezone(timedelta(hours=1))
    # 10:30+01:00 == 09:30Z, overlaps 09:00Z-10:00Z
    with pytest.raises(ConflictError):
        _book(repo, room_a, _dt(10, 30, plus_one), _dt(11, 30, plus_one), title="TZ clash")
    assert len(_bookings_for(repo, room_a)) == 1


def test_create_booking_touching_across_time_zones_is_allowed(repo, room_a):
    _book(repo, room_a, _dt(9), _dt(10))
    plus_one = timezone(timedelta(hours=1))
    # 11:00+01:00 == 10:00Z, starts exactly when the other ends
    _book(repo, room_a, _dt(11, 0, plus_one), _dt(12, 0, plus_one), title="TZ touch")
    assert len(_bookings_for(repo, room_a)) == 2
