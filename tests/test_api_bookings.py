import pytest

from conftest import BOOKING_DEFAULTS, make_booking, make_room


def assert_error(response, status_code):
    assert response.status_code == status_code, response.text
    assert response.headers["content-type"].startswith("application/json")
    body = response.json()
    assert "detail" in body
    assert body["detail"]
    return body


def booking_payload(room_id, **overrides):
    return {**BOOKING_DEFAULTS, "room_id": room_id, **overrides}


def list_bookings(client, **params):
    response = client.get("/api/bookings", params=params)
    assert response.status_code == 200, response.text
    return response.json()


# ------------------------------------------------------------------- create


def test_create_booking_returns_201_and_utc_shape(client):
    room = make_room(client, capacity=6)
    response = client.post(
        "/api/bookings",
        json=booking_payload(
            room["id"],
            attendees=4,
            start="2030-01-15T10:00:00+01:00",
            end="2030-01-15T11:30:00+01:00",
        ),
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert set(body) == {"id", "room_id", "title", "organiser", "attendees", "start", "end"}
    assert isinstance(body["id"], int)
    assert body["room_id"] == room["id"]
    assert body["title"] == BOOKING_DEFAULTS["title"]
    assert body["organiser"] == BOOKING_DEFAULTS["organiser"]
    assert body["attendees"] == 4
    assert body["start"] == "2030-01-15T09:00:00Z"
    assert body["end"] == "2030-01-15T10:30:00Z"


def test_create_booking_unknown_room_404(client):
    response = client.post("/api/bookings", json=booking_payload(9999))
    assert_error(response, 404)
    assert list_bookings(client) == []


@pytest.mark.parametrize("field", ["title", "organiser"])
@pytest.mark.parametrize("value", ["", "   "])
def test_empty_title_or_organiser_rejected(client, field, value):
    room = make_room(client)
    response = client.post("/api/bookings", json=booking_payload(room["id"], **{field: value}))
    assert_error(response, 422)
    assert list_bookings(client) == []


@pytest.mark.parametrize("attendees", [0, -1, 5])
def test_attendees_out_of_range_rejected(client, attendees):
    room = make_room(client, capacity=4)
    response = client.post(
        "/api/bookings", json=booking_payload(room["id"], attendees=attendees)
    )
    assert_error(response, 422)
    assert list_bookings(client) == []


def test_attendees_equal_to_capacity_allowed(client):
    room = make_room(client, capacity=4)
    booking = make_booking(client, room_id=room["id"], attendees=4)
    assert booking["attendees"] == 4


@pytest.mark.parametrize(
    ("start", "end"),
    [
        ("2030-01-15T09:00:00Z", "2030-01-15T09:00:00Z"),
        ("2030-01-15T10:00:00+01:00", "2030-01-15T09:00:00Z"),
        ("2030-01-15T10:00:00Z", "2030-01-15T09:00:00Z"),
    ],
)
def test_end_not_after_start_rejected(client, start, end):
    room = make_room(client)
    response = client.post(
        "/api/bookings", json=booking_payload(room["id"], start=start, end=end)
    )
    assert_error(response, 422)
    assert list_bookings(client) == []


@pytest.mark.parametrize(
    ("start", "end"),
    [
        ("2030-01-15T09:00:00", "2030-01-15T10:00:00Z"),
        ("2030-01-15T09:00:00Z", "2030-01-15T10:00:00"),
        ("2030-01-15T09:00:00", "2030-01-15T10:00:00"),
    ],
)
def test_naive_datetimes_rejected(client, start, end):
    room = make_room(client)
    response = client.post(
        "/api/bookings", json=booking_payload(room["id"], start=start, end=end)
    )
    assert_error(response, 422)
    assert list_bookings(client) == []


# ----------------------------------------------------------------- conflicts


def test_overlapping_booking_conflicts_and_is_not_stored(client):
    room = make_room(client)
    make_booking(client, room_id=room["id"])
    before = list_bookings(client)
    response = client.post(
        "/api/bookings",
        json=booking_payload(
            room["id"], start="2030-01-15T09:30:00Z", end="2030-01-15T10:30:00Z"
        ),
    )
    assert_error(response, 409)
    assert list_bookings(client) == before


def test_back_to_back_bookings_allowed(client):
    room = make_room(client)
    make_booking(client, room_id=room["id"])
    after = make_booking(
        client, room_id=room["id"], start="2030-01-15T10:00:00Z", end="2030-01-15T11:00:00Z"
    )
    before = make_booking(
        client, room_id=room["id"], start="2030-01-15T08:00:00Z", end="2030-01-15T09:00:00Z"
    )
    assert after["start"] == "2030-01-15T10:00:00Z"
    assert before["end"] == "2030-01-15T09:00:00Z"
    assert len(list_bookings(client, room_id=room["id"])) == 3


def test_same_time_in_other_room_allowed(client):
    first = make_room(client)
    second = make_room(client)
    make_booking(client, room_id=first["id"])
    make_booking(client, room_id=second["id"])
    assert len(list_bookings(client)) == 2


def test_overlap_detected_across_time_zones(client):
    room = make_room(client)
    make_booking(
        client,
        room_id=room["id"],
        start="2030-01-15T10:00:00+01:00",
        end="2030-01-15T11:00:00+01:00",
    )
    response = client.post(
        "/api/bookings",
        json=booking_payload(
            room["id"], start="2030-01-15T09:30:00Z", end="2030-01-15T10:30:00Z"
        ),
    )
    assert_error(response, 409)
    assert len(list_bookings(client)) == 1


# ---------------------------------------------------------------------- list


def test_list_bookings_sorted_by_start(client):
    room = make_room(client)
    for start, end in [
        ("2030-01-15T14:00:00Z", "2030-01-15T15:00:00Z"),
        ("2030-01-15T09:00:00Z", "2030-01-15T10:00:00Z"),
        ("2030-01-15T12:00:00+01:00", "2030-01-15T13:00:00+01:00"),
    ]:
        make_booking(client, room_id=room["id"], start=start, end=end)
    starts = [b["start"] for b in list_bookings(client)]
    assert starts == [
        "2030-01-15T09:00:00Z",
        "2030-01-15T11:00:00Z",
        "2030-01-15T14:00:00Z",
    ]


def test_list_bookings_room_filter(client):
    first = make_room(client)
    second = make_room(client)
    a = make_booking(client, room_id=first["id"])
    b = make_booking(client, room_id=second["id"])
    assert [x["id"] for x in list_bookings(client, room_id=first["id"])] == [a["id"]]
    assert [x["id"] for x in list_bookings(client, room_id=second["id"])] == [b["id"]]
    assert {x["id"] for x in list_bookings(client)} == {a["id"], b["id"]}


def test_list_bookings_date_filter(client):
    room = make_room(client)
    spanning = make_booking(
        client, room_id=room["id"], start="2030-01-14T23:00:00Z", end="2030-01-15T01:00:00Z"
    )
    other_room = make_room(client)
    ending_at_midnight = make_booking(
        client, room_id=other_room["id"], start="2030-01-14T22:00:00Z", end="2030-01-15T00:00:00Z"
    )
    same_day = make_booking(client, room_id=room["id"])
    next_day = make_booking(
        client, room_id=room["id"], start="2030-01-16T00:00:00Z", end="2030-01-16T01:00:00Z"
    )
    ids = [b["id"] for b in list_bookings(client, date="2030-01-15")]
    assert ids == [spanning["id"], same_day["id"]]
    assert ending_at_midnight["id"] not in ids
    assert next_day["id"] not in ids


@pytest.mark.parametrize("value", ["2030-13-01", "2030-02-30", "15/01/2030", "2030-1-5", "x"])
def test_list_bookings_invalid_date_rejected(client, value):
    response = client.get("/api/bookings", params={"date": value})
    assert_error(response, 422)


# -------------------------------------------------------------------- delete


def test_delete_booking_then_rebook_same_slot(client):
    room = make_room(client)
    booking = make_booking(client, room_id=room["id"])
    response = client.delete(f"/api/bookings/{booking['id']}")
    assert response.status_code == 204
    assert response.content == b""
    assert list_bookings(client) == []
    response = client.post("/api/bookings", json=booking_payload(room["id"]))
    assert response.status_code == 201, response.text


def test_delete_unknown_booking_404(client):
    assert_error(client.delete("/api/bookings/9999"), 404)


# ------------------------------------------------------------------ escaping


def test_organiser_html_stored_and_returned_verbatim(client):
    organiser = '<img src=x onerror="alert(1)">&amp;'
    booking = make_booking(client, organiser=organiser)
    assert booking["organiser"] == organiser
    assert list_bookings(client)[0]["organiser"] == organiser
