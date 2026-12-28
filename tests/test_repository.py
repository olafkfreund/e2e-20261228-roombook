import pytest

from roombook import db, repository
from roombook.repository import ConflictError, DomainValidationError, NotFoundError
from roombook.schemas import BookingCreate
from roombook.timeutil import parse_aware, parse_day, to_us


@pytest.fixture
def db_path(tmp_path):
    path = tmp_path / "data" / "test.db"
    db.init_db(path)
    return path


def us(text):
    return to_us(parse_aware(text))


def book(db_path, room_id, start, end, attendees=2, title="Sync", organiser="Ada"):
    return repository.create_booking(
        db_path,
        BookingCreate(
            room_id=room_id,
            title=title,
            organiser=organiser,
            attendees=attendees,
            start=start,
            end=end,
        ),
    )


# --------------------------------------------------------------------- rooms


def test_create_and_get_room(db_path):
    room = repository.create_room(db_path, "  Atlas  ", 6)
    assert room == {"id": room["id"], "name": "Atlas", "capacity": 6}
    assert repository.get_room(db_path, room["id"]) == room


def test_get_missing_room(db_path):
    with pytest.raises(NotFoundError, match="Room not found"):
        repository.get_room(db_path, 999)


@pytest.mark.parametrize("dup", ["Atlas", "atlas", "ATLAS", "  Atlas ", " aTlAs"])
def test_duplicate_room_names_rejected(db_path, dup):
    repository.create_room(db_path, "Atlas", 4)
    with pytest.raises(ConflictError, match="A room with this name already exists"):
        repository.create_room(db_path, dup, 10)
    assert len(repository.list_rooms(db_path)) == 1


def test_list_rooms_ordered_by_name_key(db_path):
    repository.create_room(db_path, "zeta", 2)
    repository.create_room(db_path, "Alpha", 3)
    repository.create_room(db_path, "beta", 1)
    assert [r["name"] for r in repository.list_rooms(db_path)] == ["Alpha", "beta", "zeta"]


# ------------------------------------------------------------------ bookings


def test_create_booking_returns_utc(db_path):
    room = repository.create_room(db_path, "Atlas", 4)
    b = book(db_path, room["id"], "2027-03-01T10:00:00+01:00", "2027-03-01T11:30:00+01:00")
    assert b == {
        "id": b["id"],
        "room_id": room["id"],
        "title": "Sync",
        "organiser": "Ada",
        "attendees": 2,
        "start": "2027-03-01T09:00:00Z",
        "end": "2027-03-01T10:30:00Z",
    }
    assert repository.list_bookings(db_path) == [b]


def test_create_booking_accepts_mapping(db_path):
    room = repository.create_room(db_path, "Atlas", 4)
    b = repository.create_booking(
        db_path,
        {
            "room_id": room["id"],
            "title": "Plan",
            "organiser": "Bo",
            "attendees": 1,
            "start": "2027-03-01T09:00:00Z",
            "end": "2027-03-01T10:00:00Z",
        },
    )
    assert b["start"] == "2027-03-01T09:00:00Z"


def test_booking_unknown_room(db_path):
    with pytest.raises(NotFoundError, match="Room not found"):
        book(db_path, 42, "2027-03-01T09:00:00Z", "2027-03-01T10:00:00Z")


def test_attendees_over_capacity(db_path):
    room = repository.create_room(db_path, "Atlas", 4)
    book(db_path, room["id"], "2027-03-01T09:00:00Z", "2027-03-01T10:00:00Z", attendees=4)
    with pytest.raises(DomainValidationError):
        book(db_path, room["id"], "2027-03-01T11:00:00Z", "2027-03-01T12:00:00Z", attendees=5)
    assert len(repository.list_bookings(db_path)) == 1


@pytest.mark.parametrize(
    "start,end",
    [
        ("2027-03-01T09:30:00Z", "2027-03-01T10:30:00Z"),  # overlaps the end
        ("2027-03-01T08:30:00Z", "2027-03-01T09:30:00Z"),  # overlaps the start
        ("2027-03-01T09:15:00Z", "2027-03-01T09:45:00Z"),  # inside
        ("2027-03-01T08:00:00Z", "2027-03-01T11:00:00Z"),  # contains
        ("2027-03-01T09:00:00Z", "2027-03-01T10:00:00Z"),  # identical
    ],
)
def test_overlap_rejected(db_path, start, end):
    room = repository.create_room(db_path, "Atlas", 4)
    book(db_path, room["id"], "2027-03-01T09:00:00Z", "2027-03-01T10:00:00Z")
    with pytest.raises(ConflictError, match="Room is already booked for this time"):
        book(db_path, room["id"], start, end)
    assert len(repository.list_bookings(db_path)) == 1


def test_touching_bookings_allowed(db_path):
    room = repository.create_room(db_path, "Atlas", 4)
    book(db_path, room["id"], "2027-03-01T09:00:00Z", "2027-03-01T10:00:00Z")
    book(db_path, room["id"], "2027-03-01T10:00:00Z", "2027-03-01T11:00:00Z")
    book(db_path, room["id"], "2027-03-01T08:00:00Z", "2027-03-01T09:00:00Z")
    assert len(repository.list_bookings(db_path)) == 3


def test_same_time_other_room_allowed(db_path):
    a = repository.create_room(db_path, "Atlas", 4)
    b = repository.create_room(db_path, "Boreas", 4)
    book(db_path, a["id"], "2027-03-01T09:00:00Z", "2027-03-01T10:00:00Z")
    book(db_path, b["id"], "2027-03-01T09:00:00Z", "2027-03-01T10:00:00Z")
    assert len(repository.list_bookings(db_path)) == 2


def test_mixed_timezone_overlap(db_path):
    room = repository.create_room(db_path, "Atlas", 4)
    book(db_path, room["id"], "2027-03-01T09:00:00Z", "2027-03-01T10:00:00Z")
    # 10:30+01:00 == 09:30Z -> overlaps
    with pytest.raises(ConflictError):
        book(db_path, room["id"], "2027-03-01T10:30:00+01:00", "2027-03-01T11:30:00+01:00")
    # 05:00-05:00 == 10:00Z -> touches, allowed
    b = book(db_path, room["id"], "2027-03-01T05:00:00-05:00", "2027-03-01T06:00:00-05:00")
    assert b["start"] == "2027-03-01T10:00:00Z"


def test_list_bookings_sorted_and_room_filter(db_path):
    a = repository.create_room(db_path, "Atlas", 4)
    b = repository.create_room(db_path, "Boreas", 4)
    late = book(db_path, a["id"], "2027-03-01T15:00:00Z", "2027-03-01T16:00:00Z")
    early = book(db_path, b["id"], "2027-03-01T08:00:00Z", "2027-03-01T09:00:00Z")
    mid = book(db_path, a["id"], "2027-03-01T11:00:00Z", "2027-03-01T12:00:00Z")
    assert repository.list_bookings(db_path) == [early, mid, late]
    assert repository.list_bookings(db_path, room_id=a["id"]) == [mid, late]
    assert repository.list_bookings(db_path, room_id=999) == []


def test_day_filter_includes_previous_day_start(db_path):
    room = repository.create_room(db_path, "Atlas", 4)
    overnight = book(db_path, room["id"], "2027-02-28T22:00:00Z", "2027-03-01T01:00:00Z")
    same_day = book(db_path, room["id"], "2027-03-01T09:00:00Z", "2027-03-01T10:00:00Z")
    prev_day = book(db_path, room["id"], "2027-02-28T20:00:00Z", "2027-02-28T21:00:00Z")
    starts_next_day = book(db_path, room["id"], "2027-03-02T00:00:00Z", "2027-03-02T01:00:00Z")
    # Ends exactly at the start of the day (in another room): excluded.
    other = repository.create_room(db_path, "Boreas", 4)
    touching = book(db_path, other["id"], "2027-02-28T22:30:00-01:00", "2027-03-01T00:00:00Z")

    result = repository.list_bookings(db_path, day=parse_day("2027-03-01"))
    assert result == [overnight, same_day]
    assert prev_day not in result
    assert starts_next_day not in result
    assert touching not in result
    assert repository.list_bookings(db_path, day=parse_day("2027-02-28")) == [prev_day, overnight, touching]


def test_delete_booking_frees_time(db_path):
    room = repository.create_room(db_path, "Atlas", 4)
    b = book(db_path, room["id"], "2027-03-01T09:00:00Z", "2027-03-01T10:00:00Z")
    with pytest.raises(ConflictError):
        book(db_path, room["id"], "2027-03-01T09:00:00Z", "2027-03-01T10:00:00Z")
    repository.delete_booking(db_path, b["id"])
    assert repository.list_bookings(db_path) == []
    again = book(db_path, room["id"], "2027-03-01T09:00:00Z", "2027-03-01T10:00:00Z")
    assert again["id"] != b["id"]


def test_delete_missing_booking(db_path):
    with pytest.raises(NotFoundError, match="Booking not found"):
        repository.delete_booking(db_path, 123)


def test_delete_twice(db_path):
    room = repository.create_room(db_path, "Atlas", 4)
    b = book(db_path, room["id"], "2027-03-01T09:00:00Z", "2027-03-01T10:00:00Z")
    repository.delete_booking(db_path, b["id"])
    with pytest.raises(NotFoundError):
        repository.delete_booking(db_path, b["id"])


# -------------------------------------------------------------- availability


def test_available_rooms_filters_and_orders(db_path):
    big = repository.create_room(db_path, "Big", 10)
    small_b = repository.create_room(db_path, "beta", 4)
    small_a = repository.create_room(db_path, "Alpha", 4)
    tiny = repository.create_room(db_path, "Tiny", 2)
    busy = repository.create_room(db_path, "Busy", 3)
    book(db_path, busy["id"], "2027-03-01T09:00:00Z", "2027-03-01T10:00:00Z")

    start, end = us("2027-03-01T09:30:00Z"), us("2027-03-01T10:30:00Z")
    rooms = repository.available_rooms(db_path, start, end, 1)
    assert [r["id"] for r in rooms] == [tiny["id"], small_a["id"], small_b["id"], big["id"]]

    rooms = repository.available_rooms(db_path, start, end, 3)
    assert [r["name"] for r in rooms] == ["Alpha", "beta", "Big"]

    # Touching the busy booking is free.
    rooms = repository.available_rooms(
        db_path, us("2027-03-01T10:00:00Z"), us("2027-03-01T11:00:00Z"), 3
    )
    assert [r["name"] for r in rooms] == ["Busy", "Alpha", "beta", "Big"]

    assert repository.available_rooms(db_path, start, end, 11) == []


# ---------------------------------------------------------------- persistence


def test_persistence_across_fresh_init(db_path):
    room = repository.create_room(db_path, "Atlas", 4)
    b = book(db_path, room["id"], "2027-03-01T09:00:00Z", "2027-03-01T10:00:00Z")

    db.init_db(db_path)  # simulate a restart on the same file

    assert repository.list_rooms(db_path) == [room]
    assert repository.list_bookings(db_path) == [b]
    with pytest.raises(ConflictError):
        repository.create_room(db_path, "atlas", 2)
    with pytest.raises(ConflictError):
        book(db_path, room["id"], "2027-03-01T09:30:00Z", "2027-03-01T10:30:00Z")
