from datetime import datetime, timedelta, timezone

import pytest

from roombook.timeutil import format_utc, from_us, parse_aware, parse_day, to_us


def test_parse_z_suffix():
    dt = parse_aware("2027-03-01T09:00:00Z")
    assert dt == datetime(2027, 3, 1, 9, tzinfo=timezone.utc)
    assert dt.utcoffset() == timedelta(0)


def test_offsets_normalise_to_same_instant():
    a = parse_aware("2027-03-01T09:00:00Z")
    b = parse_aware("2027-03-01T10:00:00+01:00")
    c = parse_aware("2027-03-01T04:00:00-05:00")
    assert a == b == c
    assert to_us(a) == to_us(b) == to_us(c)
    assert b.tzinfo == timezone.utc and c.tzinfo == timezone.utc


@pytest.mark.parametrize("value", ["2027-03-01T09:00:00", "2027-03-01 09:00"])
def test_naive_rejected(value):
    with pytest.raises(ValueError):
        parse_aware(value)


def test_date_only_rejected():
    with pytest.raises(ValueError):
        parse_aware("2027-03-01")


@pytest.mark.parametrize("value", ["", "garbage", "2027-13-01T09:00:00Z", "tomorrow"])
def test_garbage_rejected(value):
    with pytest.raises(ValueError):
        parse_aware(value)


@pytest.mark.parametrize("value", [None, 123, 1.5, ["2027-03-01T09:00:00Z"]])
def test_non_string_rejected(value):
    with pytest.raises(ValueError):
        parse_aware(value)


def test_us_round_trip():
    dt = parse_aware("2027-03-01T09:00:00.250000+02:00")
    us = to_us(dt)
    assert isinstance(us, int)
    assert from_us(us) == dt
    assert from_us(0) == datetime(1970, 1, 1, tzinfo=timezone.utc)


def test_to_us_rejects_naive():
    with pytest.raises(ValueError):
        to_us(datetime(2027, 3, 1, 9))


def test_format_utc():
    assert format_utc(parse_aware("2027-03-01T10:00:00+01:00")) == "2027-03-01T09:00:00Z"
    assert format_utc(to_us(parse_aware("2027-03-01T09:00:00Z"))) == "2027-03-01T09:00:00Z"
    assert format_utc(parse_aware("2027-03-01T09:00:00.5Z")) == "2027-03-01T09:00:00.500000Z"


def test_parse_day():
    start, end = parse_day("2027-03-01")
    assert start == to_us(datetime(2027, 3, 1, tzinfo=timezone.utc))
    assert end == to_us(datetime(2027, 3, 2, tzinfo=timezone.utc))
    assert end - start == 24 * 3600 * 1_000_000


@pytest.mark.parametrize(
    "value", ["", "2027-3-1", "20270301", "2027-02-30", "2027-03-01T00:00:00Z", None, 20270301]
)
def test_parse_day_rejects_invalid(value):
    with pytest.raises(ValueError):
        parse_day(value)
