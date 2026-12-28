# Criterion (AC#5): when many clients book the same slot concurrently, exactly one
# returns 201 and all others return 409 (data-layer atomicity).
# Data-layer form: 25 threads calling repository.create_booking for the same slot
# produce exactly one success and 24 ConflictErrors.
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest

from roombook import db, repository
from roombook.repository import ConflictError


@pytest.fixture
def db_path(tmp_path):
    """Fresh SQLite database file with the schema created."""
    path = tmp_path / "roombook_concurrency.db"
    db.init_db(path)
    return path


@pytest.fixture
def room_id(db_path):
    room = repository.create_room(
        db_path, name=f"Room-{uuid.uuid4().hex[:8]}", capacity=10
    )
    return room["id"]


@pytest.mark.slow
def test_create_booking_25_concurrent_same_slot_exactly_one_success(db_path, room_id):
    thread_count = 25
    barrier = threading.Barrier(thread_count)
    start = "2030-01-15T10:00:00Z"
    end = "2030-01-15T11:00:00Z"

    def attempt(i):
        barrier.wait()
        try:
            repository.create_booking(
                db_path,
                {
                    "room_id": room_id,
                    "title": f"Meeting {i}",
                    "organiser": f"user{i}@example.com",
                    "attendees": 1,
                    "start": start,
                    "end": end,
                },
            )
            return "success"
        except ConflictError:
            return "conflict"

    with ThreadPoolExecutor(max_workers=25) as pool:
        results = list(pool.map(attempt, range(25)))

    assert len(results) == 25
    assert results.count("success") == 1
    assert results.count("conflict") == 24
