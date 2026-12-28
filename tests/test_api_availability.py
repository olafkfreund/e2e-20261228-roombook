import pytest

from conftest import make_booking, make_room

START = "2030-01-15T09:00:00Z"
END = "2030-01-15T10:00:00Z"


def assert_error(response, status_code):
    assert response.status_code == status_code, response.text
    assert response.headers["content-type"].startswith("application/json")
    body = response.json()
    assert "detail" in body
    assert body["detail"]
    return body


def available(client, **params):
    query = {"start": START, "end": END, **params}
    response = client.get("/api/availability", params=query)
    assert response.status_code == 200, response.text
    return response.json()


def available_ids(client, **params):
    return [room["id"] for room in available(client, **params)]


# ---------------------------------------------------------------- free rooms


def test_no_rooms_returns_empty_list(client):
    assert available(client) == []


def test_returns_room_shape(client):
    room = make_room(client, name="Atlas", capacity=4)
    assert available(client) == [room]


def test_returns_only_rooms_free_for_whole_period(client):
    free = make_room(client, name="Free", capacity=4)
    busy = make_room(client, name="Busy", capacity=4)
    make_booking(client, room_id=busy["id"], start=START, end=END)

    assert available_ids(client) == [free["id"]]


@pytest.mark.parametrize(
    ("start", "end"),
    [
        ("2030-01-15T08:30:00Z", "2030-01-15T09:30:00Z"),  # overlaps the start
        ("2030-01-15T09:30:00Z", "2030-01-15T10:30:00Z"),  # overlaps the end
        ("2030-01-15T09:15:00Z", "2030-01-15T09:45:00Z"),  # inside the period
        ("2030-01-15T08:00:00Z", "2030-01-15T11:00:00Z"),  # covers the period
    ],
)
def test_partially_overlapping_booking_excludes_room(client, start, end):
    free = make_room(client, capacity=4)
    busy = make_room(client, capacity=4)
    make_booking(client, room_id=busy["id"], start=start, end=end)

    assert available_ids(client) == [free["id"]]


@pytest.mark.parametrize(
    ("start", "end"),
    [
        ("2030-01-15T08:00:00Z", START),  # ends exactly when the period starts
        (END, "2030-01-15T11:00:00Z"),  # starts exactly when the period ends
    ],
)
def test_touching_booking_does_not_exclude_room(client, start, end):
    room = make_room(client, capacity=4)
    make_booking(client, room_id=room["id"], start=start, end=end)

    assert available_ids(client) == [room["id"]]


def test_booking_in_other_offset_overlapping_excludes_room(client):
    room = make_room(client, capacity=4)
    make_booking(
        client,
        room_id=room["id"],
        start="2030-01-15T10:30:00+01:00",
        end="2030-01-15T11:30:00+01:00",
    )

    assert available_ids(client) == []


def test_query_with_offset_is_compared_as_instant(client):
    room = make_room(client, capacity=4)
    make_booking(client, room_id=room["id"], start=START, end=END)

    # 10:00+01:00 to 11:00+01:00 is the same period as 09:00Z to 10:00Z.
    assert (
        available_ids(client, start="2030-01-15T10:00:00+01:00", end="2030-01-15T11:00:00+01:00")
        == []
    )
    # 11:00+01:00 is 10:00Z, so this period only touches the booking.
    assert available_ids(
        client, start="2030-01-15T11:00:00+01:00", end="2030-01-15T12:00:00+01:00"
    ) == [room["id"]]


def test_cancelled_booking_frees_room(client):
    room = make_room(client, capacity=4)
    booking = make_booking(client, room_id=room["id"], start=START, end=END)
    assert available_ids(client) == []

    response = client.delete(f"/api/bookings/{booking['id']}")
    assert response.status_code == 204, response.text

    assert available_ids(client) == [room["id"]]


# ------------------------------------------------------------------ capacity


def test_capacity_defaults_to_one(client):
    single = make_room(client, name="Single", capacity=1)
    large = make_room(client, name="Large", capacity=10)

    assert available_ids(client) == [single["id"], large["id"]]


def test_capacity_filter_excludes_smaller_rooms(client):
    make_room(client, name="Small", capacity=3)
    exact = make_room(client, name="Exact", capacity=4)
    large = make_room(client, name="Large", capacity=10)

    assert available_ids(client, capacity=4) == [exact["id"], large["id"]]


def test_capacity_filter_with_no_matching_rooms(client):
    make_room(client, capacity=4)
    assert available(client, capacity=5) == []


# ------------------------------------------------------------------- sorting


def test_sorted_by_capacity_then_name_case_insensitive(client):
    big_alpha = make_room(client, name="alpha", capacity=10)
    small_charlie = make_room(client, name="Charlie", capacity=2)
    small_bravo = make_room(client, name="bravo", capacity=2)
    small_alpha = make_room(client, name="Alpha Room", capacity=2)
    medium_zulu = make_room(client, name="Zulu", capacity=5)

    assert available_ids(client) == [
        small_alpha["id"],
        small_bravo["id"],
        small_charlie["id"],
        medium_zulu["id"],
        big_alpha["id"],
    ]


# ---------------------------------------------------------------- validation


@pytest.mark.parametrize(
    "end",
    [START, "2030-01-15T08:00:00Z", "2030-01-15T10:00:00+01:00"],
    ids=["equal", "before", "equal-other-offset"],
)
def test_end_not_after_start_422(client, end):
    make_room(client)
    response = client.get("/api/availability", params={"start": START, "end": end})
    assert_error(response, 422)


@pytest.mark.parametrize(
    ("start", "end"),
    [
        ("2030-01-15T09:00:00", END),
        (START, "2030-01-15T10:00:00"),
        ("2030-01-15T09:00:00", "2030-01-15T10:00:00"),
    ],
    ids=["naive-start", "naive-end", "both-naive"],
)
def test_naive_times_422(client, start, end):
    make_room(client)
    response = client.get("/api/availability", params={"start": start, "end": end})
    assert_error(response, 422)


@pytest.mark.parametrize("value", ["not-a-date", ""])
def test_unparseable_times_422(client, value):
    response = client.get("/api/availability", params={"start": value, "end": END})
    assert_error(response, 422)


@pytest.mark.parametrize("capacity", [0, -1, "many"])
def test_invalid_capacity_422(client, capacity):
    make_room(client)
    response = client.get(
        "/api/availability", params={"start": START, "end": END, "capacity": capacity}
    )
    assert_error(response, 422)


@pytest.mark.parametrize(
    "params",
    [{"end": END}, {"start": START}, {}],
    ids=["missing-start", "missing-end", "missing-both"],
)
def test_missing_start_or_end_422(client, params):
    make_room(client)
    response = client.get("/api/availability", params=params)
    assert_error(response, 422)
