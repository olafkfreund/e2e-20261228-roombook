"""End-to-end tests against a real ``python -m roombook`` server process.

Each server is launched with ``sys.executable -m roombook`` on a free port with
its database under ``tmp_path``; the fixture waits for ``GET /health`` and
terminates every process it started during teardown.
"""

from __future__ import annotations

import socket
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import httpx
import pytest

from conftest import BOOKING_DEFAULTS
from roombook.__main__ import build_parser

STARTUP_TIMEOUT = 15.0
CONCURRENT_REQUESTS = 25


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@dataclass
class Server:
    process: subprocess.Popen[bytes]
    port: int
    db: Path
    log: Path

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def stop(self) -> None:
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=5)


def _wait_until_ready(server: Server) -> None:
    deadline = time.monotonic() + STARTUP_TIMEOUT
    while time.monotonic() < deadline:
        if server.process.poll() is not None:
            raise RuntimeError(
                f"server exited with code {server.process.returncode}:\n{server.log.read_text()}"
            )
        try:
            if httpx.get(f"{server.base_url}/health", timeout=1.0).status_code == 200:
                return
        except httpx.TransportError:
            pass
        time.sleep(0.1)
    server.stop()
    raise RuntimeError(f"server not ready within {STARTUP_TIMEOUT}s:\n{server.log.read_text()}")


@pytest.fixture
def start_server(tmp_path) -> Iterator[Callable[..., Server]]:
    """Factory starting a server (no ``--host``, so the default applies)."""
    started: list[Server] = []

    def _start(db: Path | None = None) -> Server:
        db = db if db is not None else tmp_path / "rb.db"
        port = _free_port()
        log = tmp_path / f"server-{len(started)}.log"
        with log.open("wb") as log_file:
            process = subprocess.Popen(
                [sys.executable, "-m", "roombook", "--port", str(port), "--db", str(db)],
                stdout=log_file,
                stderr=subprocess.STDOUT,
            )
        server = Server(process=process, port=port, db=db, log=log)
        started.append(server)
        _wait_until_ready(server)
        return server

    yield _start

    for server in started:
        server.stop()


def _create_room(base_url: str, name: str = "Boardroom") -> dict:
    response = httpx.post(f"{base_url}/api/rooms", json={"name": name, "capacity": 10})
    assert response.status_code == 201, response.text
    return response.json()


def test_db_file_is_created_when_missing(tmp_path, start_server):
    db = tmp_path / "nested-missing" / "rb.db"
    db.parent.mkdir()
    assert not db.exists()

    start_server(db)

    assert db.exists()


def test_concurrent_identical_bookings_yield_exactly_one_success(start_server):
    server = start_server()
    room = _create_room(server.base_url)
    payload = {**BOOKING_DEFAULTS, "room_id": room["id"]}
    barrier = threading.Barrier(CONCURRENT_REQUESTS)

    def attempt(_: int) -> int:
        with httpx.Client(base_url=server.base_url, timeout=30.0) as client:
            barrier.wait(timeout=30)
            return client.post("/api/bookings", json=payload).status_code

    with ThreadPoolExecutor(CONCURRENT_REQUESTS) as pool:
        statuses = list(pool.map(attempt, range(CONCURRENT_REQUESTS)))

    assert statuses.count(201) == 1, statuses
    assert statuses.count(409) == CONCURRENT_REQUESTS - 1, statuses

    bookings = httpx.get(f"{server.base_url}/api/bookings").json()
    assert len(bookings) == 1
    assert bookings[0]["room_id"] == room["id"]


def test_data_persists_across_restarts(tmp_path, start_server):
    db = tmp_path / "rb.db"
    first = start_server(db)
    room = _create_room(first.base_url, "Persistent Room")
    response = httpx.post(
        f"{first.base_url}/api/bookings", json={**BOOKING_DEFAULTS, "room_id": room["id"]}
    )
    assert response.status_code == 201, response.text
    booking = response.json()
    first.stop()

    second = start_server(db)

    rooms = httpx.get(f"{second.base_url}/api/rooms").json()
    bookings = httpx.get(f"{second.base_url}/api/bookings").json()
    assert [r["id"] for r in rooms] == [room["id"]]
    assert rooms[0]["name"] == "Persistent Room"
    assert [b["id"] for b in bookings] == [booking["id"]]


def test_parser_defaults():
    args = build_parser().parse_args([])

    assert args.host == "127.0.0.1"
    assert args.port == 8000
    assert args.db == "roombook.db"


def _non_loopback_ipv4() -> str | None:
    candidates: set[str] = set()
    # Connecting a UDP socket sends no packets; it only selects a route/source IP.
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("10.255.255.255", 1))
            candidates.add(sock.getsockname()[0])
    except OSError:
        pass
    try:
        candidates.update(socket.gethostbyname_ex(socket.gethostname())[2])
    except OSError:
        pass
    for ip in sorted(candidates):
        if not ip.startswith("127.") and ip != "0.0.0.0":
            return ip
    return None


def test_default_host_binds_loopback_only(start_server):
    server = start_server()

    assert httpx.get(f"http://127.0.0.1:{server.port}/health").status_code == 200

    ip = _non_loopback_ipv4()
    if ip is None:
        pytest.skip("no non-loopback local IPv4 address available")
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(2.0)
        try:
            sock.connect((ip, server.port))
        except OSError:
            return  # refused/unreachable: not listening on all interfaces
    pytest.fail(f"server without --host is reachable on non-loopback address {ip}")
