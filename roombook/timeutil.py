"""Pure time helpers.

All instants are stored and compared as integer UTC epoch microseconds so that
overlap checks are exact and independent of the client's time zone offset.
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone

_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
_DAY_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
_DAY_US = 24 * 60 * 60 * 1_000_000


def parse_aware(value: object) -> datetime:
    """Parse an ISO 8601 string with a time zone into an aware UTC datetime.

    Accepts a trailing ``Z`` or a ``+HH:MM``/``-HH:MM`` offset. Raises
    ``ValueError`` for non-strings, unparseable text, and naive input
    (including date-only strings such as ``2027-03-01``).
    """
    if not isinstance(value, str):
        raise ValueError("datetime must be an ISO 8601 string")
    try:
        dt = datetime.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"invalid ISO 8601 datetime: {value!r}") from exc
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError(f"datetime must include a time zone: {value!r}")
    return dt.astimezone(timezone.utc)


def to_us(dt: datetime) -> int:
    """Convert an aware datetime to integer UTC epoch microseconds."""
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError("datetime must be timezone-aware")
    return (dt - _EPOCH) // timedelta(microseconds=1)


def from_us(us: int) -> datetime:
    """Convert integer UTC epoch microseconds to an aware UTC datetime."""
    return _EPOCH + timedelta(microseconds=us)


def format_utc(value: datetime | int) -> str:
    """Format as ``YYYY-MM-DDTHH:MM:SSZ``, adding ``.ffffff`` only if needed."""
    dt = from_us(value) if isinstance(value, int) else value
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError("datetime must be timezone-aware")
    dt = dt.astimezone(timezone.utc)
    text = dt.strftime("%Y-%m-%dT%H:%M:%S")
    if dt.microsecond:
        text += f".{dt.microsecond:06d}"
    return text + "Z"


def parse_day(value: object) -> tuple[int, int]:
    """Return the ``[D, D+1)`` UTC window for a ``YYYY-MM-DD`` day in microseconds."""
    if not isinstance(value, str) or not _DAY_RE.fullmatch(value):
        raise ValueError(f"date must be YYYY-MM-DD: {value!r}")
    try:
        day = date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"invalid date: {value!r}") from exc
    start = to_us(datetime(day.year, day.month, day.day, tzinfo=timezone.utc))
    return start, start + _DAY_US
