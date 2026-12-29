"""Run the tools on the examples of the page about writing less code."""

import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

EXAMPLES = Path(__file__).parent / "concise"

SHORT = SimpleNamespace(title="Emma", author="Austen", pages=474, genre="novel")
LONG = SimpleNamespace(title="Ulysses", author="Joyce", pages=730, genre="novel")
BOOKS = [SHORT, LONG, LONG]

# Each expression has to give the same result before and after.
CALLS = {
    "conditions": [
        "[is_long(book) for book in BOOKS]",
        "[is_draft(name) for name in ('draft-1', 'tmp', 'final')]",
        "[shelf_of({'novel': 'A'}, genre) for genre in ('novel', 'poem')]",
        "[fee(days, 14) for days in (1, 14, 15, 99, 100)]",
    ],
    "collections": [
        "genres(BOOKS)",
        "pages_by_title(BOOKS)",
        "[has_author(BOOKS, name) for name in ('Joyce', 'Woolf')]",
    ],
    "syntax": ["[Library({'A': ['Emma']}).find(title) for title in ('Emma', 'It')]"],
    "versions": ["read_settings('level = \"comments\"')"],
    "by_hand": [
        "Book('Emma', 'Austen')",
        "Book('Emma', 'Austen') == Book('Emma', 'Austen', 0)",
        "Book('Emma', 'Austen') == Book('Emma', 'Austen', 474)",
        "Book('Emma', 'Austen') == 'Emma'",
        "long_titles(BOOKS)",
        "sorted(count_authors(BOOKS).items())",
    ],
}


def read(name: str) -> str:
    """Return the text of an example."""
    return (EXAMPLES / name).read_text(encoding="utf-8")


def run(command: str, directory: Path) -> str:
    """Run a command such as `ruff format` and return what it prints.

    The tests that need this are skipped without the tools. `just docs` has them.
    """
    pytest.importorskip(command.split(maxsplit=1)[0])
    result = subprocess.run(
        [sys.executable, "-m", *command.split()],
        cwd=directory,
        capture_output=True,
        encoding="utf-8",
        check=False,
    )
    assert not result.stderr, result.stderr
    return result.stdout.replace("\\", "/")


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """Return a directory with the configuration that the page shows."""
    shutil.copy(EXAMPLES / "pyproject.toml", tmp_path)
    return tmp_path


def test_every_pair_is_tested() -> None:
    """A new example needs calls that compare it."""
    for moment in ("before", "after"):
        names = {path.name.split(".")[0] for path in EXAMPLES.glob(f"*.{moment}.txt")}
        assert names == set(CALLS)


@pytest.mark.parametrize("name", CALLS)
def test_shorter_code_does_the_same(name: str) -> None:
    """The code is shorter, and gives the same results."""
    before, after = read(f"{name}.before.txt"), read(f"{name}.after.txt")
    assert len(after) < len(before)
    for call in CALLS[name]:
        results = []
        for source in (before, after):
            # Dataclasses look up the module that they are in.
            names = {"BOOKS": BOOKS, "__name__": __name__}
            exec(source, names)
            results.append(repr(eval(call, names)))
        assert results[0] == results[1], call


@pytest.mark.parametrize("name", [name for name in CALLS if name != "by_hand"])
def test_ruff_makes_the_change(name: str, project: Path) -> None:
    """The commands on the page turn the first version into the second."""
    module = project / "example.py"
    module.write_text(read(f"{name}.before.txt"), encoding="utf-8")
    for command in read("fix.console").splitlines():
        run(command.removeprefix("$ "), project)
    assert module.read_text(encoding="utf-8") == read(f"{name}.after.txt")


def test_ruff_reports_the_loop(project: Path) -> None:
    """The page says that Ruff finds one of the changes to make by hand."""
    for moment, found in (("before", True), ("after", False)):
        (project / "books.py").write_text(read(f"by_hand.{moment}.txt"), "utf-8")
        assert ("PERF401" in run("ruff check", project)) is found


def test_mypy(project: Path) -> None:
    """Mypy prints what the page shows, and Vulture doesn't find this code."""
    (project / "src").mkdir()
    shutil.copy(EXAMPLES / "loans.txt", project / "src" / "loans.py")
    command, _, output = read("mypy.console").partition("\n")
    assert run(command.removeprefix("$ "), project) == output
    (project / "pyproject.toml").unlink()
    assert "unreachable" not in run("vulture src", project)


@pytest.mark.parametrize("name", ["vulture", "whitelist"])
def test_vulture(name: str, project: Path) -> None:
    """The commands print what the page shows."""
    (project / "src").mkdir()
    shutil.copy(EXAMPLES / "library.txt", project / "src" / "library.py")
    shutil.copy(EXAMPLES / "whitelist.txt", project / "whitelist.py")
    command, _, output = read(f"{name}.console").partition("\n")
    assert run(command.removeprefix("$ "), project) == output


def test_vulture_without_the_setting(project: Path) -> None:
    """The setting is what keeps public names out of the list."""
    (project / "src").mkdir()
    shutil.copy(EXAMPLES / "library.txt", project / "src" / "library.py")
    assert "export_all" not in run("vulture", project)
    (project / "pyproject.toml").unlink()
    assert "unused method 'export_all'" in run("vulture src", project)
