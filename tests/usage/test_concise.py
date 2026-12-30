"""Run Ruff on the examples of the page about writing less code."""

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

    The isolated tests don't have Ruff, so they skip this. `just test` does have it.
    """
    pytest.importorskip("ruff")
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


@pytest.mark.parametrize("moment", ["before", "after"])
def test_every_example_is_compared(moment: str) -> None:
    """A new example needs calls that compare it."""
    names = {path.name.split(".")[0] for path in EXAMPLES.glob(f"*.{moment}.txt")}
    assert names == CALLS.keys(), "CALLS has other examples than the folder"


@pytest.mark.parametrize("name", CALLS)
def test_shorter_code_does_the_same(name: str, subtests: pytest.Subtests) -> None:
    """The code is shorter, and gives the same results."""
    before, after = read(f"{name}.before.txt"), read(f"{name}.after.txt")
    with subtests.test("it is shorter"):
        assert len(after) < len(before)
    for call in CALLS[name]:
        results = []
        for source in (before, after):
            # Dataclasses look up the module that they are in.
            names = {"BOOKS": BOOKS, "__name__": __name__}
            exec(source, names)
            results.append(repr(eval(call, names)))
        with subtests.test(call):
            assert results[1] == results[0], "the shorter code gives another result"


@pytest.mark.parametrize("name", [name for name in CALLS if name != "by_hand"])
def test_ruff_makes_the_change(name: str, project: Path) -> None:
    """The commands on the page turn the first version into the second."""
    module = project / "example.py"
    module.write_text(read(f"{name}.before.txt"), encoding="utf-8")
    for command in read("fix.console").splitlines():
        run(command.removeprefix("$ "), project)
    assert module.read_text(encoding="utf-8") == read(f"{name}.after.txt")


@pytest.mark.parametrize(
    ("moment", "found"),
    [
        pytest.param("before", True, id="before"),
        pytest.param("after", False, id="after"),
    ],
)
def test_ruff_reports_the_loop(project: Path, moment: str, *, found: bool) -> None:
    """The page says that Ruff finds one of the changes to make by hand."""
    (project / "books.py").write_text(read(f"by_hand.{moment}.txt"), "utf-8")
    output = run("ruff check", project)
    assert ("PERF401" in output) is found, output
