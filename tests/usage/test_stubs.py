"""Run the tools on the examples of the page about type stubs."""

import os
import shlex
import subprocess
import sys
import venv
from pathlib import Path

import pytest

from tests.e2e.conftest import Environment
from tests.e2e.conftest import run as run_checked

# The isolated tests don't have mypy, but `just docs` does.
pytest.importorskip("mypy")

EXAMPLES = Path(__file__).parent / "stubs"
# Mypy is often compiled, and then `python -m mypy.stubgen` does not work.
TOOLS = {
    "stubgen": "from mypy.stubgen import main; main()",
    "stubtest": "import sys; from mypy.stubtest import main; sys.exit(main())",
    "mypy": "from mypy.__main__ import console_entry; console_entry()",
}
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


def check(example: str, directory: Path, *options: str) -> None:
    """Run the command in an example, and compare what it prints."""
    command, _, shown = read(example).partition("\n")
    words = shlex.split(command.removeprefix("$ "))
    # The tools import the library, as if it was installed.
    variables = {**os.environ, "PYTHONPATH": "src", "PYTHONUTF8": "1"}
    while "=" in words[0]:
        name, _, value = words.pop(0).partition("=")
        variables[name] = value
    result = subprocess.run(
        [sys.executable, "-c", TOOLS[words[0]], *options, *words[1:]],
        cwd=directory,
        env=variables,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        encoding="utf-8",
        check=False,
    )
    assert result.stdout.replace("\\", "/") == shown


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """Return a project with the library, and with stubs made by stubgen."""
    package = tmp_path / "src" / "shelf"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text(PACKAGE, encoding="utf-8")
    (package / "loans.py").write_text(read("loans.txt"), encoding="utf-8")
    check("stubgen.console", tmp_path)
    return tmp_path


def test_stubgen(project: Path) -> None:
    """The stub is the one on the page."""
    stub = project / "stubs" / "shelf" / "loans.pyi"
    assert stub.read_text(encoding="utf-8") == read("loans.pyi.txt")


def test_stubtest(project: Path) -> None:
    """It accepts new stubs, and notices when the code changes after that."""
    check("stubtest.console", project)
    module = project / "src" / "shelf" / "loans.py"
    source = read("loans.txt").replace("days: int", "period: int")
    module.write_text(source.replace("days=days", "days=period"), encoding="utf-8")
    check("stale.console", project)


@pytest.mark.network
def test_two_wheels(project: Path) -> None:
    """The library has no type information until the stubs are installed."""
    # These should be left out of the wheel.
    for name in ("py.typed", "loans.pyi"):
        (project / "src" / "shelf" / name).touch()
    (project / "pyproject.toml").write_text(LIBRARY + read("library.toml"), "utf-8")
    (project / "stubs" / "pyproject.toml").write_text(read("pyproject.toml"), "utf-8")
    (project / "app.py").write_text(read("app.txt"), encoding="utf-8")

    venv.create(project / "env", with_pip=True)
    environment = Environment(project / "env")
    python = environment.command("python")
    for source in (project, project / "stubs"):
        # This downloads the build backend.
        output = project / "dist"
        run_checked([python, "-m", "pip", "wheel", "--no-deps", "-w", output, source])
    [library] = (project / "dist").glob("shelf-1.4.0-*.whl")
    [stubs] = (project / "dist").glob("shelf_stubs-1.4.0-*.whl")

    # Mypy should find the installed library, not the source.
    app = project / "app"
    app.mkdir()
    (project / "app.py").rename(app / "app.py")
    environment.pip("install", library)
    installed = {path.name for path in (environment.site / "shelf").glob("*.*")}
    assert installed == {"__init__.py", "loans.py"}
    check("without.console", app, "--python-executable", str(python))
    environment.pip("install", stubs)
    environment.pip("check")
    check("with.console", app, "--python-executable", str(python))


def test_typing_dependency(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The example runs without typing_extensions, and mypy still understands it."""
    monkeypatch.setitem(sys.modules, "typing_extensions", None)
    names: dict[str, object] = {}
    exec(read("isbn.txt"), names)
    is_isbn = names["is_isbn"]
    assert callable(is_isbn)
    assert is_isbn("978-0-14-143958-7")
    assert not is_isbn(9780141439587)

    (tmp_path / "isbn.py").write_text(read("isbn.txt"), encoding="utf-8")
    # Without site packages, mypy only has the stubs that it brings itself.
    command = [sys.executable, "-m", "mypy", "--strict", "--no-site-packages"]
    run_checked([*command, tmp_path / "isbn.py"])
