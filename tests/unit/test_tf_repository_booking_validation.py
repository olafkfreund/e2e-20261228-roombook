# AC#3: An unknown room returns 404; attendees above the capacity of the room returns 422.
# At the repository layer: create_booking raises NotFoundError for an unknown room
# and DomainValidationError when attendees exceed the room capacity.
import pytest

from roombook import db
from roombook.repository import (
    DomainValidationError,
    NotFoundError,
    create_booking,
    create_room,
)

START = "2026-01-05T09:00:00+00:00"
END = "2026-01-05T10:00:00+00:00"


@pytest.fixture
def db_path(tmp_path):
    path = tmp_path / "roombook.db"
    db.init_db(path)
    return path


@pytest.fixture
def room(db_path):
    return create_room(db_path, name="Board Room", capacity=4)


def _booking(room_id, attendees):
    return {
        "room_id": room_id,
        "title": "Planning",
        "organiser": "Alice",
        "attendees": attendees,
        "start": START,
        "end": END,
    }


def test_create_booking_unknown_room_raises_not_found(db_path):
    with pytest.raises(NotFoundError):
        create_booking(db_path, _booking(999999, 1))


def test_create_booking_attendees_above_capacity_raises_validation_error(db_path, room):
    with pytest.raises(DomainValidationError):
        create_booking(db_path, _booking(room["id"], 5))


def test_create_booking_attendees_equal_capacity_succeeds(db_path, room):
    booking = create_booking(db_path, _booking(room["id"], 4))
    assert booking["attendees"] == 4
