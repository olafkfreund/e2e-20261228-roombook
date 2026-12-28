# Criterion (AC#2): An empty name or a capacity below 1 returns 422.
# At the schema level: RoomCreate rejects empty/whitespace-only names and
# capacity below 1 with a pydantic ValidationError.
import pytest
from pydantic import ValidationError

from roombook.schemas import RoomCreate


@pytest.mark.parametrize(
    "name",
    ["", " ", "   ", "\t", "\n", " \t\n "],
    ids=["empty", "single-space", "multi-space", "tab", "newline", "mixed-whitespace"],
)
def test_room_create_empty_or_whitespace_name_raises_validation_error(name):
    with pytest.raises(ValidationError):
        RoomCreate(name=name, capacity=4)


@pytest.mark.parametrize(
    "capacity",
    [0, -1, -100],
    ids=["zero", "minus-one", "minus-hundred"],
)
def test_room_create_capacity_below_one_raises_validation_error(capacity):
    with pytest.raises(ValidationError):
        RoomCreate(name="Board Room", capacity=capacity)


def test_room_create_capacity_one_is_accepted():
    room = RoomCreate(name="Board Room", capacity=1)
    assert room.capacity == 1


def test_room_create_valid_name_is_accepted():
    room = RoomCreate(name="Board Room", capacity=4)
    assert room.name.strip() == "Board Room"
