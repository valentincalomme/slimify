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
def test_types_are_in_a_wheel_of_their_own(
    tmp_path: Path, subtests: pytest.Subtests
) -> None:
    """Only those who check types have to download them."""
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

    with subtests.test("the package has only code"):
        assert installed("shelf") == {"__init__.py", "loans.py"}
    with subtests.test("the stubs are where type checkers look"):
        assert installed("shelf-stubs") == {"__init__.pyi", "loans.pyi"}


def test_types_need_no_package_at_runtime(monkeypatch: pytest.MonkeyPatch) -> None:
    """The example uses typing_extensions, but runs without it."""
    monkeypatch.setitem(sys.modules, "typing_extensions", None)
    names: dict[str, object] = {}
    exec(read("isbn.txt"), names)
    is_isbn = names["is_isbn"]
    assert callable(is_isbn), "the example defines another function"
    assert is_isbn("978-0-14-143958-7"), "a text can be an ISBN"
    assert not is_isbn(9780141439587), "a number is not an ISBN"
