# Criterion (AC#2): A name that already exists, ignoring case and outer spaces,
# returns 409; GET /api/rooms sorted by name, ignoring case.
# At repository level: create_room raises ConflictError for such a duplicate
# (and does not store it), and list_rooms orders rooms case-insensitively by name.
# A room is {"id": int, "name": str, "capacity": int}.

import pytest

from roombook import db, repository
from roombook.repository import ConflictError


@pytest.fixture
def db_path(tmp_path):
    path = str(tmp_path / "roombook.db")
    db.init_db(path)
    return path


def _get(room, field):
    return room[field] if isinstance(room, dict) else getattr(room, field)


def _name_capacity(rooms):
    return [(_get(r, "name"), _get(r, "capacity")) for r in rooms]


def test_create_room_new_name_returns_room_with_name_and_capacity(db_path):
    room = repository.create_room(db_path, "Alpha", 4)
    assert _get(room, "name") == "Alpha"
    assert _get(room, "capacity") == 4
    assert isinstance(_get(room, "id"), int)


def test_create_room_new_room_is_listed_with_its_capacity(db_path):
    created = repository.create_room(db_path, "Alpha", 4)
    rooms = repository.list_rooms(db_path)
    assert [(_get(r, "id"), _get(r, "name"), _get(r, "capacity")) for r in rooms] == [
        (_get(created, "id"), "Alpha", 4)
    ]


@pytest.mark.parametrize(
    "duplicate",
    ["alpha", "ALPHA", "  Alpha  ", " aLpHa", "Alpha ", "Alpha"],
    ids=["lower", "upper", "outer-spaces", "mixed-leading-space", "trailing-space", "exact"],
)
def test_create_room_duplicate_name_ignoring_case_and_spaces_raises_conflict(db_path, duplicate):
    repository.create_room(db_path, "Alpha", 4)
    with pytest.raises(ConflictError):
        repository.create_room(db_path, duplicate, 6)
    assert _name_capacity(repository.list_rooms(db_path)) == [("Alpha", 4)]


def test_create_room_duplicate_name_is_not_stored_and_original_unchanged(db_path):
    original = repository.create_room(db_path, "Alpha", 4)
    with pytest.raises(ConflictError):
        repository.create_room(db_path, "  ALPHA ", 6)
    rooms = repository.list_rooms(db_path)
    assert len(rooms) == 1
    assert _get(rooms[0], "id") == _get(original, "id")
    assert _get(rooms[0], "name") == "Alpha"
    assert _get(rooms[0], "capacity") == 4


def test_create_room_different_name_does_not_conflict(db_path):
    repository.create_room(db_path, "Alpha", 4)
    other = repository.create_room(db_path, "Alpha 2", 5)
    assert _get(other, "name") == "Alpha 2"
    assert _get(other, "capacity") == 5
    assert _name_capacity(repository.list_rooms(db_path)) == [
        ("Alpha", 4),
        ("Alpha 2", 5),
    ]


def test_list_rooms_sorted_by_name_ignoring_case(db_path):
    for name, capacity in [("delta", 4), ("Bravo", 5), ("alpha", 6), ("Charlie", 7)]:
        repository.create_room(db_path, name, capacity)
    rooms = repository.list_rooms(db_path)
    assert _name_capacity(rooms) == [
        ("alpha", 6),
        ("Bravo", 5),
        ("Charlie", 7),
        ("delta", 4),
    ]


def test_list_rooms_empty_database_returns_empty_list(db_path):
    assert list(repository.list_rooms(db_path)) == []
