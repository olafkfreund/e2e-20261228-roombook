# AC#6: date keeps bookings that overlap that day in UTC, including one that
# began the day before.
#
# Subject: roombook/repository.py::list_bookings — the day window for
# 2027-03-02 is [2027-03-02T00:00:00Z, 2027-03-03T00:00:00Z). A booking that
# began on 2027-03-01 and runs past midnight overlaps the day and is kept; a
# booking that ends exactly at 2027-03-02T00:00:00Z does not overlap and is
# excluded.
import pytest

from roombook import db, repository
from roombook.timeutil import parse_day


DAY = "2027-03-02"


def _titles(bookings):
    return [b["title"] for b in bookings]


@pytest.fixture
def db_path(tmp_path):
    path = tmp_path / "roombook.db"
    db.init_db(path)
    return path


@pytest.fixture
def room_id(db_path):
    room = repository.create_room(db_path, "Board Room", 10)
    return room["id"]


def _book(db_path, room_id, title, start, end):
    return repository.create_booking(
        db_path,
        {
            "room_id": room_id,
            "title": title,
            "organiser": "Alice",
            "attendees": 2,
            "start": start,
            "end": end,
        },
    )


def _list_day(db_path, day):
    return repository.list_bookings(db_path, day=parse_day(day))


def test_list_bookings_overnight_from_prior_day_is_kept(db_path, room_id):
    _book(db_path, room_id, "Overnight", "2027-03-01T22:00:00Z", "2027-03-02T02:00:00Z")

    result = _list_day(db_path, DAY)

    assert _titles(result) == ["Overnight"]


def test_list_bookings_ending_exactly_at_day_start_is_excluded(db_path, room_id):
    _book(db_path, room_id, "Ends At Midnight", "2027-03-01T22:00:00Z", "2027-03-02T00:00:00Z")

    result = _list_day(db_path, DAY)

    assert _titles(result) == []


def test_list_bookings_starting_exactly_at_next_day_start_is_excluded(db_path, room_id):
    _book(db_path, room_id, "Next Day", "2027-03-03T00:00:00Z", "2027-03-03T01:00:00Z")

    result = _list_day(db_path, DAY)

    assert _titles(result) == []


def test_list_bookings_day_window_mixed_keeps_only_overlapping_sorted_by_start(db_path, room_id):
    # "Ends At Midnight" and "Overnight" overlap in time, so they go in
    # separate rooms (the repository rejects same-room overlaps).
    other_room_id = repository.create_room(db_path, "Side Room", 10)["id"]
    _book(db_path, room_id, "Afternoon", "2027-03-02T14:00:00Z", "2027-03-02T15:00:00Z")
    _book(db_path, other_room_id, "Ends At Midnight", "2027-03-01T23:00:00Z", "2027-03-02T00:00:00Z")
    _book(db_path, room_id, "Overnight", "2027-03-01T23:30:00Z", "2027-03-02T01:00:00Z")
    _book(db_path, room_id, "Prior Day", "2027-03-01T09:00:00Z", "2027-03-01T10:00:00Z")
    _book(db_path, room_id, "Next Day", "2027-03-03T00:00:00Z", "2027-03-03T01:00:00Z")

    result = _list_day(db_path, DAY)

    assert _titles(result) == ["Overnight", "Afternoon"]


def test_list_bookings_overnight_with_non_utc_offset_is_kept(db_path, room_id):
    # 2027-03-01T20:00-05:00 == 2027-03-02T01:00Z; overlaps 2027-03-02 in UTC.
    _book(db_path, room_id, "Offset", "2027-03-01T19:00:00-05:00", "2027-03-01T21:00:00-05:00")

    result = _list_day(db_path, DAY)

    assert _titles(result) == ["Offset"]
