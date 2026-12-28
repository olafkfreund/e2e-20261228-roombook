# Criterion (AC#10 + spec Data): Text from users never runs as HTML; every error
# response is JSON with a `detail` field.
# Subtask: SecurityHeadersMiddleware adds Content-Security-Policy,
# X-Content-Type-Options: nosniff and Referrer-Policy: no-referrer to every
# response including errors, and turns unhandled exceptions into a JSON 500
# with a `detail` field.
import pytest
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.testclient import TestClient

from roombook.app import SecurityHeadersMiddleware


@pytest.fixture
def client():
    # Bare app with only the middleware under test (no Exception handler
    # registered), so unhandled errors must be caught by the middleware itself.
    app = FastAPI()

    @app.get("/ok")
    def ok():
        return {"status": "ok"}

    @app.get("/page")
    def page():
        return HTMLResponse("<html><body>hi</body></html>")

    @app.get("/notfound")
    def notfound():
        raise HTTPException(status_code=404, detail="Room not found")

    @app.get("/boom")
    def boom():
        raise RuntimeError("unexpected failure")

    app.add_middleware(SecurityHeadersMiddleware)
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c


PATHS = ["/ok", "/page", "/notfound", "/missing-route", "/boom"]
PATH_IDS = ["json-200", "html-200", "http-404", "route-404", "unhandled-500"]


@pytest.mark.parametrize("path", PATHS, ids=PATH_IDS)
def test_security_headers_any_response_has_nosniff(client, path):
    resp = client.get(path)
    assert resp.headers.get("X-Content-Type-Options") == "nosniff"


@pytest.mark.parametrize("path", PATHS, ids=PATH_IDS)
def test_security_headers_any_response_has_referrer_policy_no_referrer(client, path):
    resp = client.get(path)
    assert resp.headers.get("Referrer-Policy") == "no-referrer"


@pytest.mark.parametrize("path", PATHS, ids=PATH_IDS)
def test_security_headers_any_response_has_content_security_policy(client, path):
    resp = client.get(path)
    csp = resp.headers.get("Content-Security-Policy")
    assert csp is not None and csp.strip() != ""


def test_security_headers_csp_does_not_allow_unsafe_inline_script(client):
    resp = client.get("/page")
    csp = resp.headers.get("Content-Security-Policy", "")
    directives = {
        d.strip().split(" ", 1)[0]: d.strip()
        for d in csp.split(";")
        if d.strip()
    }
    script_policy = directives.get("script-src", directives.get("default-src", ""))
    assert "'unsafe-inline'" not in script_policy


def test_security_headers_unhandled_exception_returns_500(client):
    resp = client.get("/boom")
    assert resp.status_code == 500


def test_security_headers_unhandled_exception_returns_json_with_detail(client):
    resp = client.get("/boom")
    assert resp.headers.get("content-type", "").startswith("application/json")
    body = resp.json()
    assert isinstance(body, dict) and "detail" in body


def test_security_headers_http_error_passes_through_with_detail(client):
    resp = client.get("/notfound")
    assert resp.status_code == 404
    assert resp.json()["detail"] == "Room not found"


def test_security_headers_success_response_body_unchanged(client):
    resp = client.get("/ok")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}
