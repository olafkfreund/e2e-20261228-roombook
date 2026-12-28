import pytest

from conftest import make_room


def assert_error(response, status_code):
    assert response.status_code == status_code, response.text
    assert response.headers["content-type"].startswith("application/json")
    body = response.json()
    assert "detail" in body
    assert body["detail"]
    return body


# -------------------------------------------------------------------- health


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


# ------------------------------------------------------------------- create


def test_create_room_returns_201_and_shape(client):
    response = client.post("/api/rooms", json={"name": "Atlas", "capacity": 6})
    assert response.status_code == 201
    body = response.json()
    assert set(body) == {"id", "name", "capacity"}
    assert isinstance(body["id"], int)
    assert body["name"] == "Atlas"
    assert body["capacity"] == 6


def test_create_room_strips_outer_spaces(client):
    room = make_room(client, "  Orion  ", 4)
    assert room["name"] == "Orion"


@pytest.mark.parametrize("duplicate", ["Atlas", "atlas", "ATLAS", "  Atlas  ", " aTlAs"])
def test_duplicate_room_name_conflicts(client, duplicate):
    make_room(client, "Atlas", 6)
    response = client.post("/api/rooms", json={"name": duplicate, "capacity": 3})
    assert_error(response, 409)
    assert len(client.get("/api/rooms").json()) == 1


@pytest.mark.parametrize("name", ["", " ", "   \t  "])
def test_empty_or_whitespace_name_rejected(client, name):
    response = client.post("/api/rooms", json={"name": name, "capacity": 4})
    assert_error(response, 422)


@pytest.mark.parametrize("capacity", [0, -1])
def test_non_positive_capacity_rejected(client, capacity):
    response = client.post("/api/rooms", json={"name": "Atlas", "capacity": capacity})
    assert_error(response, 422)


@pytest.mark.parametrize(
    "payload",
    [{}, {"name": "Atlas"}, {"capacity": 4}],
    ids=["empty", "missing-capacity", "missing-name"],
)
def test_missing_fields_rejected(client, payload):
    response = client.post("/api/rooms", json=payload)
    assert_error(response, 422)


def test_invalid_rooms_are_not_stored(client):
    client.post("/api/rooms", json={"name": " ", "capacity": 4})
    client.post("/api/rooms", json={"name": "Atlas", "capacity": 0})
    client.post("/api/rooms", json={"name": "Atlas"})
    assert client.get("/api/rooms").json() == []


# --------------------------------------------------------------------- list


def test_list_rooms_empty(client):
    response = client.get("/api/rooms")
    assert response.status_code == 200
    assert response.json() == []


def test_list_rooms_sorted_case_insensitively(client):
    for name in ("beta", "Alpha", "charlie"):
        make_room(client, name, 4)
    response = client.get("/api/rooms")
    assert response.status_code == 200
    rooms = response.json()
    assert [room["name"] for room in rooms] == ["Alpha", "beta", "charlie"]
    for room in rooms:
        assert set(room) == {"id", "name", "capacity"}


# ------------------------------------------------------------------- errors


def test_unknown_route_returns_json_404(client):
    response = client.get("/api/does-not-exist")
    assert_error(response, 404)
