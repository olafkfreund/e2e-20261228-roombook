# Criterion (AC#3): An empty title or organiser, attendees below 1, an end that
# is not after start, or a time without a time zone returns 422.
# At the schema level, BookingCreate must reject these inputs with a
# pydantic ValidationError (which FastAPI turns into 422).
from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from roombook.schemas import BookingCreate


def _valid_payload(**overrides):
    payload = {
        "room_id": 1,
        "title": "Sprint planning",
        "organiser": "Alice",
        "attendees": 1,
        "start": "2027-03-01T09:00:00Z",
        "end": "2027-03-01T10:00:00Z",
    }
    payload.update(overrides)
    return payload


def test_booking_create_valid_payload_is_accepted():
    booking = BookingCreate(**_valid_payload())
    assert booking.title == "Sprint planning"
    assert booking.organiser == "Alice"
    assert booking.attendees == 1


def test_booking_create_aware_datetime_objects_are_accepted():
    start = datetime(2027, 3, 1, 9, 0, tzinfo=timezone.utc)
    # 11:00+01:00 is 10:00 UTC, one hour after start
    end = datetime(2027, 3, 1, 11, 0, tzinfo=timezone(timedelta(hours=1)))
    # BookingCreate takes start/end as strict ISO 8601 strings
    booking = BookingCreate(
        **_valid_payload(start=start.isoformat(), end=end.isoformat())
    )
    assert booking.attendees == 1


@pytest.mark.parametrize(
    "title",
    ["", "   "],
    ids=["empty", "whitespace_only"],
)
def test_booking_create_empty_title_raises_validation_error(title):
    with pytest.raises(ValidationError):
        BookingCreate(**_valid_payload(title=title))


@pytest.mark.parametrize(
    "organiser",
    ["", "   "],
    ids=["empty", "whitespace_only"],
)
def test_booking_create_empty_organiser_raises_validation_error(organiser):
    with pytest.raises(ValidationError):
        BookingCreate(**_valid_payload(organiser=organiser))


@pytest.mark.parametrize(
    "attendees",
    [0, -1],
    ids=["zero", "negative"],
)
def test_booking_create_attendees_below_1_raises_validation_error(attendees):
    with pytest.raises(ValidationError):
        BookingCreate(**_valid_payload(attendees=attendees))


def test_booking_create_attendees_equal_1_is_accepted():
    booking = BookingCreate(**_valid_payload(attendees=1))
    assert booking.attendees == 1


@pytest.mark.parametrize(
    "start,end",
    [
        ("2027-03-01T10:00:00Z", "2027-03-01T10:00:00Z"),
        ("2027-03-01T10:00:00Z", "2027-03-01T09:00:00Z"),
        ("2027-03-01T10:00:00+01:00", "2027-03-01T09:00:00Z"),
    ],
    ids=["end_equals_start", "end_before_start", "end_equals_start_other_tz"],
)
def test_booking_create_end_not_after_start_raises_validation_error(start, end):
    with pytest.raises(ValidationError):
        BookingCreate(**_valid_payload(start=start, end=end))


@pytest.mark.parametrize(
    "field,value",
    [
        ("start", "2027-03-01T09:00:00"),
        ("end", "2027-03-01T10:00:00"),
        ("start", datetime(2027, 3, 1, 9, 0).isoformat()),
        ("end", datetime(2027, 3, 1, 10, 0).isoformat()),
    ],
    ids=["naive_start_str", "naive_end_str", "naive_start_obj", "naive_end_obj"],
)
def test_booking_create_time_without_time_zone_raises_validation_error(field, value):
    with pytest.raises(ValidationError):
        BookingCreate(**_valid_payload(**{field: value}))
