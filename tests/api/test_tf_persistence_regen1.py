# AC#9: Rooms and bookings are still there after the app is stopped and
# started again with the same database file.
#
# Restarting the app cannot be driven through the shared TFACTORY_TARGET_URL
# instance, so each test boots its own real server (over HTTP, no TestClient)
# on a private database file under tmp_path, writes data, stops the server,
# starts a fresh one on the same file and reads the data back.
#
# Readiness is event-driven, with no sleep polling:
#   * in-process create_app servers are handed a socket that is already
#     listening, so the kernel queues the first request until uvicorn accepts;
#   * subprocess servers are ready once uvicorn's startup line shows up on
#     stderr, which a reader thread watches and signals with an Event.
import socket
import subprocess
import sys
import threading
import uuid

import pytest
import requests
import uvicorn

from roombook.app import create_app

STARTUP_DEADLINE_S = 30


def _listening_socket():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("127.0.0.1", 0))
    sock.listen(128)
    return sock


def _free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _assert_healthy(base_url):
    resp = requests.get(f"{base_url}/health", timeout=STARTUP_DEADLINE_S)
    if resp.status_code != 200:
        raise RuntimeError(f"server at {base_url} unhealthy: {resp.status_code}")


# ---------------------------------------------------------------------------
# Helpers: run the app as a real process (python -m roombook ...)
# ---------------------------------------------------------------------------


class _ProcessServer:
    _READY_MARKERS = ("Uvicorn running on", "Application startup complete")

    def __init__(self, db_path):
        self.db_path = str(db_path)
        self.port = _free_port()
        self.base_url = f"http://127.0.0.1:{self.port}"
        self.proc = None
        self._ready = threading.Event()
        self._reader = None

    def _drain_stderr(self):
        # Keep reading until EOF so the pipe never fills; signal readiness on
        # the startup line, or on EOF so the waiter wakes up if the process died.
        for raw in iter(self.proc.stderr.readline, b""):
            line = raw.decode("utf-8", "replace")
            if any(marker in line for marker in self._READY_MARKERS):
                self._ready.set()
        self._ready.set()

    def __enter__(self):
        self.proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "roombook",
                "--host",
                "127.0.0.1",
                "--port",
                str(self.port),
                "--db",
                self.db_path,
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        self._reader = threading.Thread(target=self._drain_stderr, daemon=True)
        self._reader.start()
        try:
            if not self._ready.wait(STARTUP_DEADLINE_S):
                raise RuntimeError("server did not report startup in time")
            if self.proc.poll() is not None:
                raise RuntimeError(
                    f"server exited early with code {self.proc.returncode}"
                )
            _assert_healthy(self.base_url)
        except Exception:
            self.__exit__(None, None, None)
            raise
        return self

    def __exit__(self, *exc):
        if self.proc is not None and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=10)
        if self._reader is not None:
            self._reader.join(timeout=10)
        if self.proc is not None and self.proc.stderr is not None:
            self.proc.stderr.close()
        return False


# ---------------------------------------------------------------------------
# Helpers: run create_app(...) in-process under a real uvicorn server
# ---------------------------------------------------------------------------


class _CreateAppServer:
    def __init__(self, db_path):
        self.db_path = str(db_path)
        self.sock = None
        self.base_url = None
        self.server = None
        self.thread = None

    def __enter__(self):
        self.sock = _listening_socket()
        port = self.sock.getsockname()[1]
        self.base_url = f"http://127.0.0.1:{port}"
        app = create_app(self.db_path)
        config = uvicorn.Config(app, log_level="warning")
        self.server = uvicorn.Server(config)
        self.thread = threading.Thread(
            target=self.server.run, kwargs={"sockets": [self.sock]}, daemon=True
        )
        self.thread.start()
        try:
            _assert_healthy(self.base_url)
        except Exception:
            self.__exit__(None, None, None)
            raise
        return self

    def __exit__(self, *exc):
        if self.server is not None:
            self.server.should_exit = True
        if self.thread is not None:
            self.thread.join(timeout=10)
        if self.sock is not None:
            self.sock.close()
        return False


def _create_room_and_booking(base_url):
    suffix = uuid.uuid4().hex[:8]
    room_payload = {"name": f"Persist Room {suffix}", "capacity": 6}
    room_resp = requests.post(f"{base_url}/api/rooms", json=room_payload, timeout=10)
    assert room_resp.status_code == 201
    room = room_resp.json()

    booking_payload = {
        "room_id": room["id"],
        "title": f"Persist Meeting {suffix}",
        "organiser": f"Organiser {suffix}",
        "attendees": 4,
        "start": "2027-03-01T09:00:00Z",
        "end": "2027-03-01T10:00:00Z",
    }
    booking_resp = requests.post(
        f"{base_url}/api/bookings", json=booking_payload, timeout=10
    )
    assert booking_resp.status_code == 201
    booking = booking_resp.json()
    return room, booking


@pytest.mark.slow
def test_persistence_process_restart_same_db_keeps_rooms_and_bookings(tmp_path):
    db_file = tmp_path / "roombook.db"

    with _ProcessServer(db_file) as first:
        room, booking = _create_room_and_booking(first.base_url)

    assert db_file.exists()

    with _ProcessServer(db_file) as second:
        rooms_resp = requests.get(f"{second.base_url}/api/rooms", timeout=10)
        bookings_resp = requests.get(f"{second.base_url}/api/bookings", timeout=10)

    assert rooms_resp.status_code == 200
    assert bookings_resp.status_code == 200

    rooms_by_id = {r["id"]: r for r in rooms_resp.json()}
    assert rooms_by_id.get(room["id"]) == {
        "id": room["id"],
        "name": room["name"],
        "capacity": 6,
    }

    bookings_by_id = {b["id"]: b for b in bookings_resp.json()}
    assert bookings_by_id.get(booking["id"]) == {
        "id": booking["id"],
        "room_id": room["id"],
        "title": booking["title"],
        "organiser": booking["organiser"],
        "attendees": 4,
        "start": "2027-03-01T09:00:00Z",
        "end": "2027-03-01T10:00:00Z",
    }


@pytest.mark.slow
def test_persistence_process_restart_same_db_still_rejects_overlap(tmp_path):
    # The stored booking is still there after a restart, so it still holds the
    # room: an overlapping booking for the same room returns 409.
    db_file = tmp_path / "roombook.db"

    with _ProcessServer(db_file) as first:
        room, booking = _create_room_and_booking(first.base_url)

    with _ProcessServer(db_file) as second:
        resp = requests.post(
            f"{second.base_url}/api/bookings",
            json={
                "room_id": room["id"],
                "title": "Overlap after restart",
                "organiser": "Someone",
                "attendees": 2,
                "start": "2027-03-01T09:30:00Z",
                "end": "2027-03-01T10:30:00Z",
            },
            timeout=10,
        )

    assert resp.status_code == 409


def test_persistence_create_app_fresh_instance_same_db_returns_data(tmp_path):
    db_file = tmp_path / "roombook.db"

    with _CreateAppServer(db_file) as first:
        room, booking = _create_room_and_booking(first.base_url)

    with _CreateAppServer(db_file) as second:
        rooms_resp = requests.get(f"{second.base_url}/api/rooms", timeout=10)
        bookings_resp = requests.get(f"{second.base_url}/api/bookings", timeout=10)

    assert rooms_resp.status_code == 200
    assert bookings_resp.status_code == 200

    rooms_by_id = {r["id"]: r for r in rooms_resp.json()}
    assert rooms_by_id.get(room["id"]) == {
        "id": room["id"],
        "name": room["name"],
        "capacity": 6,
    }

    bookings_by_id = {b["id"]: b for b in bookings_resp.json()}
    assert bookings_by_id.get(booking["id"]) == {
        "id": booking["id"],
        "room_id": room["id"],
        "title": booking["title"],
        "organiser": booking["organiser"],
        "attendees": 4,
        "start": "2027-03-01T09:00:00Z",
        "end": "2027-03-01T10:00:00Z",
    }


def test_persistence_create_app_different_db_does_not_share_data(tmp_path):
    # Control: data lives in the database file, so a fresh instance on a
    # different file does not see the room.
    with _CreateAppServer(tmp_path / "a.db") as first:
        room, _ = _create_room_and_booking(first.base_url)

    with _CreateAppServer(tmp_path / "b.db") as second:
        rooms_resp = requests.get(f"{second.base_url}/api/rooms", timeout=10)

    assert rooms_resp.status_code == 200
    assert room["name"] not in [r["name"] for r in rooms_resp.json()]
