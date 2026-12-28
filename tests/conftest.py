"""Shared fixtures and factories for the HTTP API tests.

Each test gets its own SQLite file under ``tmp_path`` and a ``TestClient``
bound to a fresh application. ``make_room`` and ``make_booking`` are exposed
both as plain functions (importable from ``conftest``) and as fixtures that
return those functions.
"""

from __future__ import annotations

from collections.abc import Iterator
from itertools import count
from typing import Any

import pytest
from fastapi.testclient import TestClient

from roombook.app import create_app

_room_names = count(1)

BOOKING_DEFAULTS: dict[str, Any] = {
    "title": "Weekly sync",
    "organiser": "Ada Lovelace",
    "attendees": 2,
    "start": "2030-01-15T09:00:00Z",
    "end": "2030-01-15T10:00:00Z",
}


def make_room(client: TestClient, name: str | None = None, capacity: int = 8) -> dict[str, Any]:
    """Create a room via the API and return its JSON body (asserts 201)."""
    if name is None:
        name = f"Room {next(_room_names)}"
    response = client.post("/api/rooms", json={"name": name, "capacity": capacity})
    assert response.status_code == 201, response.text
    return response.json()


def make_booking(client: TestClient, **overrides: Any) -> dict[str, Any]:
    """Create a booking via the API with valid defaults (asserts 201).

    A new room is created unless ``room_id`` is given in ``overrides``.
    """
    payload = {**BOOKING_DEFAULTS, **overrides}
    if "room_id" not in payload:
        payload["room_id"] = make_room(client)["id"]
    response = client.post("/api/bookings", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture
def db_path(tmp_path):
    return tmp_path / "roombook-test.db"


@pytest.fixture
def client(db_path) -> Iterator[TestClient]:
    with TestClient(create_app(db_path)) as test_client:
        yield test_client


@pytest.fixture(name="make_room")
def make_room_fixture():
    return make_room


@pytest.fixture(name="make_booking")
def make_booking_fixture():
    return make_booking
