"""Tests for the static single-page frontend and its security posture."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

import roombook.app as app_module

STATIC_DIR = Path(app_module.__file__).parent / "static"

FORBIDDEN_JS = ["innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval("]


def test_index_served_as_html(client):
    response = client.get("/")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    body = response.text
    assert 'id="room-form"' in body  # add-room section
    assert 'id="booking-form"' in body  # booking section
    assert 'id="bookings-list"' in body  # bookings section
    assert "/static/app.js" in body


@pytest.mark.parametrize("path", ["/static/app.js", "/static/styles.css"])
def test_static_assets_served(client, path):
    response = client.get(path)
    assert response.status_code == 200
    assert response.content


def test_security_headers_on_index(client):
    response = client.get("/")
    assert "default-src 'self'" in response.headers["content-security-policy"]
    assert response.headers["x-content-type-options"] == "nosniff"


@pytest.mark.parametrize("token", FORBIDDEN_JS)
def test_app_js_avoids_unsafe_sinks(token):
    source = (STATIC_DIR / "app.js").read_text(encoding="utf-8")
    assert token not in source


@pytest.mark.parametrize("name", ["index.html", "app.js", "styles.css"])
def test_static_files_have_no_external_urls(name):
    source = (STATIC_DIR / name).read_text(encoding="utf-8")
    assert not re.search(r"https?://", source)


def test_index_has_no_inline_script_or_style():
    html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    for match in re.finditer(r"<script\b([^>]*)>(.*?)</script>", html, re.S | re.I):
        assert "src=" in match.group(1)
        assert match.group(2).strip() == ""
    assert not re.search(r"<style\b", html, re.I)
    assert not re.search(r"\sstyle\s*=", html, re.I)
    assert not re.search(r"\son[a-z]+\s*=", html, re.I)
