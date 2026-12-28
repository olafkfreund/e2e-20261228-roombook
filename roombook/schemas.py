"""Pydantic v2 request and response models.

Request models validate and normalise client input so that any failure maps to
a 422 response. Booking times are parsed once here into aware UTC datetimes
(``start_dt``/``end_dt``) so the repository does not need to reparse them.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    PrivateAttr,
    StrictInt,
    StringConstraints,
    field_validator,
    model_validator,
)

from roombook.timeutil import parse_aware

RoomName = Annotated[
    str, StringConstraints(strict=True, strip_whitespace=True, min_length=1, max_length=100)
]
Title = Annotated[
    str, StringConstraints(strict=True, strip_whitespace=True, min_length=1, max_length=200)
]
Organiser = Annotated[
    str, StringConstraints(strict=True, strip_whitespace=True, min_length=1, max_length=100)
]
PositiveInt = Annotated[StrictInt, Field(ge=1)]


class RoomCreate(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: RoomName
    capacity: PositiveInt


class Room(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: int
    name: str
    capacity: int


class BookingCreate(BaseModel):
    model_config = ConfigDict(extra="ignore")

    room_id: StrictInt
    title: Title
    organiser: Organiser
    attendees: PositiveInt
    start: Annotated[str, Field(strict=True)]
    end: Annotated[str, Field(strict=True)]

    _start_dt: datetime = PrivateAttr()
    _end_dt: datetime = PrivateAttr()

    @field_validator("start", "end")
    @classmethod
    def _require_time_zone(cls, value: str) -> str:
        try:
            parse_aware(value)
        except ValueError as exc:
            raise ValueError(
                f"must be an ISO 8601 datetime with a time zone (e.g. Z or +01:00): {exc}"
            ) from None
        return value

    @model_validator(mode="after")
    def _check_order(self) -> BookingCreate:
        start_dt = parse_aware(self.start)
        end_dt = parse_aware(self.end)
        if end_dt <= start_dt:
            raise ValueError("end must be after start")
        self._start_dt = start_dt
        self._end_dt = end_dt
        return self

    @property
    def start_dt(self) -> datetime:
        """Start as an aware UTC datetime."""
        return self._start_dt

    @property
    def end_dt(self) -> datetime:
        """End as an aware UTC datetime."""
        return self._end_dt


class Booking(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: int
    room_id: int
    title: str
    organiser: str
    attendees: int
    start: str
    end: str
