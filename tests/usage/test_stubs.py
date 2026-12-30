"""Build and install the examples of the page about type stubs."""

import sys
import venv
from pathlib import Path

import pytest

from tests.e2e.conftest import Environment, run

EXAMPLES = Path(__file__).parent / "stubs"
PACKAGE = """\
from shelf.loans import Loan, borrow

__all__ = ["Loan", "borrow"]
"""
LIBRARY = """\
[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[project]
name = "shelf"
version = "1.4.0"

"""


@pytest.fixture(autouse=True)
def pip_prefix() -> None:
    """Let pip install, since these tests have an environment of their own."""


def read(name: str) -> str:
    """Return the text of an example."""
    return (EXAMPLES / name).read_text(encoding="utf-8")


@pytest.mark.network
def test_two_wheels(tmp_path: Path) -> None:
    """The types are only in the wheel with the stubs, where type checkers look."""
    package, stubs = tmp_path / "src" / "shelf", tmp_path / "stubs"
    files = {
        tmp_path / "pyproject.toml": LIBRARY + read("library.toml"),
        package / "__init__.py": PACKAGE,
        package / "loans.py": read("loans.txt"),
        # These two should be left out of the wheel.
        package / "py.typed": "",
        package / "loans.pyi": "",
        stubs / "pyproject.toml": read("pyproject.toml"),
        stubs / "shelf" / "__init__.pyi": PACKAGE,
        stubs / "shelf" / "loans.pyi": read("loans.pyi.txt"),
    }
    for path, content in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    venv.create(tmp_path / "env", with_pip=True)
    environment = Environment(tmp_path / "env")
    python = environment.command("python")
    for source in (tmp_path, stubs):
        # This downloads the build backend.
        output = tmp_path / "dist"
        run([python, "-m", "pip", "wheel", "--no-deps", "-w", output, source])
    environment.pip("install", *(tmp_path / "dist").glob("*.whl"))
    environment.pip("check")

    def installed(name: str) -> set[str]:
        return {path.name for path in (environment.site / name).glob("*.*")}

    assert installed("shelf") == {"__init__.py", "loans.py"}
    assert installed("shelf-stubs") == {"__init__.pyi", "loans.pyi"}


def test_typing_dependency(monkeypatch: pytest.MonkeyPatch) -> None:
    """The example runs without typing_extensions."""
    monkeypatch.setitem(sys.modules, "typing_extensions", None)
    names: dict[str, object] = {}
    exec(read("isbn.txt"), names)
    is_isbn = names["is_isbn"]
    assert callable(is_isbn)
    assert is_isbn("978-0-14-143958-7")
    assert not is_isbn(9780141439587)
