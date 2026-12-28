# Criterion (AC#6): The optional date (YYYY-MM-DD) keeps bookings that overlap
# that day in UTC.
# Subtask: parse_day returns the [D, D+1) UTC microsecond window and rejects
# malformed or impossible dates.
import pytest

from roombook.timeutil import parse_day


@pytest.mark.parametrize(
    "day,expected_start,expected_end",
    [
        # 2024-01-01T00:00:00Z == 1704067200 s since epoch
        ("2024-01-01", 1704067200000000, 1704153600000000),
        # 1970-01-01 is the epoch itself
        ("1970-01-01", 0, 86400000000),
        # Leap day 2024-02-29T00:00:00Z == 1709164800 s
        ("2024-02-29", 1709164800000000, 1709251200000000),
        # Year end crosses into the next year: 2023-12-31T00:00:00Z == 1703980800 s
        ("2023-12-31", 1703980800000000, 1704067200000000),
    ],
    ids=["new-year-2024", "epoch", "leap-day", "year-end"],
)
def test_parse_day_valid_date_returns_utc_microsecond_window(day, expected_start, expected_end):
    start, end = parse_day(day)
    assert (start, end) == (expected_start, expected_end)


def test_parse_day_window_is_exactly_one_day_in_microseconds():
    start, end = parse_day("2025-06-15")
    assert end - start == 86400000000


@pytest.mark.parametrize(
    "day",
    ["2023-02-29", "2024-13-01", "2024-04-31", "2024-00-10", "2024-01-00", "2024-01-32"],
    ids=["non-leap-feb-29", "month-13", "april-31", "month-0", "day-0", "day-32"],
)
def test_parse_day_impossible_date_raises(day):
    with pytest.raises(ValueError):
        parse_day(day)


@pytest.mark.parametrize(
    "day",
    [
        "",
        "2024/01/05",
        "20240105",
        "05-01-2024",
        "not-a-date",
        "2024-01-05T00:00:00",
        "2024-01-05Z",
        " 2024-01-05",
    ],
    ids=[
        "empty",
        "slashes",
        "no-separators",
        "day-first",
        "garbage",
        "datetime",
        "trailing-z",
        "leading-space",
    ],
)
def test_parse_day_malformed_string_raises(day):
    with pytest.raises(ValueError):
        parse_day(day)
