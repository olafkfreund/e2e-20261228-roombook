# AC#11: README.md explains how to install, start and test the app, and pytest passes.
#
# Checks that README.md documents installing with the "test" extra, starting the app
# with `python -m roombook` (with options that match build_parser), and running pytest,
# and that pyproject.toml declares the optional dependency group "test".
import re
import tomllib
from pathlib import Path

import pytest

from roombook.__main__ import build_parser


def _project_root() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "pyproject.toml").is_file() and (parent / "README.md").is_file():
            return parent
        candidate = parent / ".worktree"
        if (candidate / "pyproject.toml").is_file() and (candidate / "README.md").is_file():
            return candidate
    pytest.fail("could not locate project root containing pyproject.toml and README.md")


@pytest.fixture(scope="module")
def project_root() -> Path:
    return _project_root()


@pytest.fixture(scope="module")
def readme_text(project_root: Path) -> str:
    return (project_root / "README.md").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def pyproject(project_root: Path) -> dict:
    with (project_root / "pyproject.toml").open("rb") as fh:
        return tomllib.load(fh)


def test_readme_exists_is_not_empty(project_root: Path):
    readme = project_root / "README.md"
    assert readme.is_file() and readme.read_text(encoding="utf-8").strip()


def test_pyproject_declares_optional_test_group(pyproject: dict):
    optional = pyproject.get("project", {}).get("optional-dependencies", {})
    assert "test" in optional


def test_pyproject_test_group_includes_pytest(pyproject: dict):
    deps = pyproject["project"]["optional-dependencies"]["test"]
    assert any(re.match(r"^\s*pytest\b", d, re.IGNORECASE) for d in deps)


def test_readme_documents_install_with_test_extra(readme_text: str):
    assert re.search(r"pip install[^\n]*\[test\]", readme_text)


def test_readme_documents_start_with_python_m_roombook(readme_text: str):
    assert "python -m roombook" in readme_text


def test_readme_documents_running_pytest(readme_text: str):
    assert re.search(r"(^|[\s`$])(python -m )?pytest\b", readme_text, re.MULTILINE)


@pytest.mark.parametrize(
    "option",
    ["--host", "--port", "--db"],
    ids=["host", "port", "db"],
)
def test_readme_mentions_start_option(readme_text: str, option: str):
    assert option in readme_text


@pytest.mark.parametrize(
    "option",
    ["--host", "--port", "--db"],
    ids=["host", "port", "db"],
)
def test_build_parser_accepts_documented_option(option: str):
    parser = build_parser()
    option_strings = {s for action in parser._actions for s in action.option_strings}
    assert option in option_strings


def test_build_parser_defaults_match_documented_start_command():
    args = build_parser().parse_args([])
    assert (args.host, int(args.port), str(args.db)) == ("127.0.0.1", 8000, "roombook.db")


def test_readme_start_command_options_parse_with_build_parser(readme_text: str):
    lines = [ln for ln in readme_text.splitlines() if "python -m roombook" in ln]
    assert lines
    parser = build_parser()
    for line in lines:
        tail = line.split("python -m roombook", 1)[1].strip().strip("`").strip()
        tokens = [t for t in tail.split() if t]
        # Every documented option must be accepted by build_parser.
        args = parser.parse_args(tokens)
        assert args is not None


def test_readme_example_start_command_uses_spec_values(readme_text: str):
    assert "python -m roombook --host 127.0.0.1 --port 8000 --db roombook.db" in readme_text or (
        "127.0.0.1" in readme_text and "8000" in readme_text and "roombook.db" in readme_text
    )
