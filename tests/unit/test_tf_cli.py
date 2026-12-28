# Criterion (AC#12): without --host the server accepts connections on 127.0.0.1 only;
# spec: CLI defaults are --host 127.0.0.1 --port 8000 --db roombook.db, and main passes
# them to uvicorn.run with an app built by create_app.
import pytest
import uvicorn

import roombook.app as app_module
from roombook.__main__ import build_parser, main


def test_build_parser_no_args_host_defaults_to_localhost():
    args = build_parser().parse_args([])
    assert args.host == "127.0.0.1"


def test_build_parser_no_args_port_defaults_to_8000():
    args = build_parser().parse_args([])
    assert args.port == 8000


def test_build_parser_no_args_db_defaults_to_roombook_db():
    args = build_parser().parse_args([])
    assert str(args.db) == "roombook.db"


@pytest.fixture
def captured_run(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    calls = []

    def fake_run(app, *args, **kwargs):
        calls.append({"app": app, "args": args, "kwargs": kwargs})

    # main() does `import uvicorn` locally, so patch the attribute on the module itself.
    monkeypatch.setattr(uvicorn, "run", fake_run)
    return calls


@pytest.fixture
def captured_create_app(monkeypatch):
    sentinel = object()
    calls = []
    real_create_app = app_module.create_app

    def fake_create_app(*args, **kwargs):
        calls.append({"args": args, "kwargs": kwargs})
        return sentinel

    # main() does `from roombook.app import create_app` locally, so patch the source module.
    monkeypatch.setattr(app_module, "create_app", fake_create_app)
    return {"calls": calls, "sentinel": sentinel, "real": real_create_app}


def test_main_no_args_calls_uvicorn_run_with_localhost_host(captured_run, captured_create_app):
    main([])
    assert len(captured_run) == 1
    assert captured_run[0]["kwargs"]["host"] == "127.0.0.1"


def test_main_no_args_calls_uvicorn_run_with_port_8000(captured_run, captured_create_app):
    main([])
    assert len(captured_run) == 1
    assert captured_run[0]["kwargs"]["port"] == 8000


def test_main_no_args_passes_app_from_create_app(captured_run, captured_create_app):
    main([])
    assert len(captured_run) == 1
    assert captured_run[0]["app"] is captured_create_app["sentinel"]


def test_main_no_args_create_app_receives_default_db_path(captured_run, captured_create_app):
    main([])
    assert len(captured_create_app["calls"]) == 1
    call = captured_create_app["calls"][0]
    passed = list(call["args"]) + list(call["kwargs"].values())
    assert any(str(v) == "roombook.db" or str(v).endswith("roombook.db") for v in passed)
