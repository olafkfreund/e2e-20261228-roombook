# Criterion (AC#4): Times are compared as instants, also when their time zones differ.
# to_us must map the same instant expressed in different offsets to the same
# integer, reject naive datetimes, and from_us must round-trip.
from datetime import datetime, timedelta, timezone

import pytest

from roombook.timeutil import from_us, to_us

UTC = timezone.utc
PLUS_2 = timezone(timedelta(hours=2))
MINUS_5 = timezone(timedelta(hours=-5))
PLUS_5_30 = timezone(timedelta(hours=5, minutes=30))


@pytest.mark.parametrize(
    "a,b",
    [
        (
            datetime(2026, 3, 10, 12, 0, tzinfo=UTC),
            datetime(2026, 3, 10, 14, 0, tzinfo=PLUS_2),
        ),
        (
            datetime(2026, 3, 10, 12, 0, tzinfo=UTC),
            datetime(2026, 3, 10, 7, 0, tzinfo=MINUS_5),
        ),
        (
            datetime(2026, 3, 10, 14, 0, tzinfo=PLUS_2),
            datetime(2026, 3, 10, 17, 30, tzinfo=PLUS_5_30),
        ),
        (
            datetime(2026, 3, 10, 23, 30, tzinfo=MINUS_5),
            datetime(2026, 3, 11, 4, 30, tzinfo=UTC),
        ),
    ],
    ids=["utc-vs-plus2", "utc-vs-minus5", "plus2-vs-plus530", "cross-midnight"],
)
def test_to_us_same_instant_different_offsets_equal_integer(a, b):
    assert to_us(a) == to_us(b)


def test_to_us_returns_int():
    assert isinstance(to_us(datetime(2026, 3, 10, 12, 0, tzinfo=UTC)), int)


def test_to_us_different_instants_differ():
    # 12:00 in +02:00 is 10:00Z, which is earlier than 12:00Z
    earlier = datetime(2026, 3, 10, 12, 0, tzinfo=PLUS_2)
    later = datetime(2026, 3, 10, 12, 0, tzinfo=UTC)
    assert to_us(earlier) < to_us(later)


def test_to_us_ordering_follows_instant_not_wall_clock():
    # 09:00 at -05:00 is 14:00Z; 13:00 at +00:00 is 13:00Z -> wall-clock 09:00 is later
    a = datetime(2026, 3, 10, 9, 0, tzinfo=MINUS_5)
    b = datetime(2026, 3, 10, 13, 0, tzinfo=UTC)
    assert to_us(a) > to_us(b)


def test_to_us_one_second_apart_is_1000000_microseconds():
    a = datetime(2026, 3, 10, 12, 0, 0, tzinfo=UTC)
    b = datetime(2026, 3, 10, 12, 0, 1, tzinfo=UTC)
    assert to_us(b) - to_us(a) == 1000000


def test_to_us_naive_datetime_rejected():
    naive = datetime(2026, 3, 10, 12, 0)
    with pytest.raises((ValueError, TypeError)):
        to_us(naive)


@pytest.mark.parametrize(
    "dt",
    [
        datetime(2026, 3, 10, 12, 0, tzinfo=UTC),
        datetime(2026, 3, 10, 14, 0, tzinfo=PLUS_2),
        datetime(2026, 3, 10, 7, 0, 0, 123456, tzinfo=MINUS_5),
        datetime(2026, 12, 31, 23, 59, 59, 999999, tzinfo=PLUS_5_30),
    ],
    ids=["utc", "plus2", "minus5-micro", "plus530-year-end"],
)
def test_from_us_round_trips_same_instant(dt):
    result = from_us(to_us(dt))
    assert result == dt


@pytest.mark.parametrize(
    "dt",
    [
        datetime(2026, 3, 10, 12, 0, tzinfo=UTC),
        datetime(2026, 3, 10, 14, 0, tzinfo=PLUS_2),
    ],
    ids=["utc", "plus2"],
)
def test_from_us_result_is_timezone_aware(dt):
    result = from_us(to_us(dt))
    assert result.tzinfo is not None and result.utcoffset() is not None


def test_to_us_from_us_integer_round_trip():
    us = to_us(datetime(2026, 3, 10, 12, 0, 0, 500000, tzinfo=UTC))
    assert to_us(from_us(us)) == us
