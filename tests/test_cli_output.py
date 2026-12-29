"""Tests for what the commands print, down to the last character.

The reports are made by hand, so these tests are fast and show every kind of line. What
the commands should print is in the directory `output`. Run the tests with the variable
UPDATE_EXAMPLES set to write the current output there, and read what changed.
"""

import os
from collections.abc import Callable
from pathlib import Path, PurePosixPath
from dataclasses import replace
from typing import cast

import pytest

from slimify import cli
from slimify.cli import _format_size, _printable, main
from slimify.dependencies import Dependencies, DirectDependency, Package
from slimify.diagnosis import Diagnosis, Need, Problem
from slimify.inspection import Category, FlaggedFile, Report
from slimify.makeup import Kind, LargeFile, Makeup, Part
from slimify.settings import Settings
from slimify.slimming import (
    COMMENTS,
    ChangedFile,
    Item,
    SkippedFile,
    SlimReport,
)
from slimify.verification import Difference, Verification

OUTPUT = Path(__file__).parent / "output"

# The same on Windows, where a real path has backslashes.
WHEEL = cast("Path", PurePosixPath("dist/demo.whl"))
SLIMMED_WHEEL = cast("Path", PurePosixPath("out/demo.whl"))
FLAGGED = (
    FlaggedFile("demo/tests/a.py", Category.TESTS, 900, 400),
    FlaggedFile("demo/tests/b.py", Category.TESTS, 50, 100),
    FlaggedFile("docs/x.md", Category.DOCS, 30, 20),
)
REPORT = Report(WHEEL, 4000, FLAGGED, ("demo/docs.py",))
MAKEUP = Makeup(
    wheel=WHEEL,
    size=4000,
    installed_size=12_000,
    parts=(
        Part(Kind.CODE, 3000, 9000, 2),
        Part(Category.TESTS, 500, 950, 2),
        Part(Kind.METADATA, 500, 2050, 3),
    ),
    largest=(LargeFile("demo/a|b.py", 2500, 8000), LargeFile("demo/c.py", 500, 1000)),
)
BIG = Package("big", "2.0", 1_500_000, ("demo", "small"))
SMALL = Package("small", "1.0", 1000, ("demo",))
DEPENDENCIES = Dependencies(
    packages=(BIG, SMALL),
    direct=(DirectDependency(BIG, 1_500_000, 1_400_000, 1),),
    counted=(BIG,),
    environment="Python 3.13 on Linux x86_64",
)
SLIMMED = SlimReport(
    wheel=WHEEL,
    output=SLIMMED_WHEEL,
    size=4000,
    new_size=2999,
    removed=FLAGGED[:2],
    changed=(ChangedFile("demo/a.py", 800, 500), ChangedFile("demo/b.py", 90, 80)),
    skipped=(SkippedFile("demo/old.py", "it is old"),),
    reads_docstrings=("demo/help.py",),
)
DRY = SlimReport(WHEEL, None, 4000, 4000, (), (), (), ())
IN_MODULE = Problem("Error: \n no", "demo.a", "demo/a.py", 7, "f(x)")
NONE_TYPE = Problem("'NoneType' has no split", "demo.b", "demo/b.py", 8)
NEEDS = (
    Need(Item("demo/x.csv"), Problem("lost y", "demo.a")),
    Need(Item("demo/c.py", COMMENTS), Problem("FAILED test_c")),
    Need(Item("demo/c.py", 3, "f"), IN_MODULE),
    Need(Item("demo/c.py", 9, "A.g"), IN_MODULE),
    Need(Item("demo/d.py", 1, "the module"), NONE_TYPE),
    Need(Item("demo/d.py", 5, "h"), Problem("x" * 201)),
    Need(Item("demo/d.py", 6, "i"), Problem("x" * 200)),
    Need(Item("demo/d.py", 7, "j"), Problem("lost z", "demo.a")),
    # The same place, but another kind of thing, so with another tip
    Need(Item("demo/z.csv"), IN_MODULE),
    Need(Item("demo/z.py", COMMENTS), IN_MODULE),
)
DIAGNOSIS = Diagnosis(
    tried=(*(need.item for need in NEEDS), Item("demo/y.csv")),
    needs=NEEDS,
    report=SLIMMED,
    size_without_needs=2900,
    not_importable=("demo.broken",),
)
HARMLESS = Diagnosis((Item("demo/c.py", COMMENTS),), (), DRY, 4000, ())


MANY = [f"demo/tests/{n:02}.py" for n in range(12)]
PACKAGES = tuple(Package(f"p{n:02}", "1", 10, ("demo",)) for n in range(12))
LONG = {
    "inspect_wheel": Report(
        WHEEL,
        4000,
        tuple(FlaggedFile(path, Category.TESTS, 10, 10) for path in MANY),
        (),
    ),
    "measure_dependencies": Dependencies(
        packages=PACKAGES,
        direct=tuple(DirectDependency(package, 10, 10, 1) for package in PACKAGES),
        counted=PACKAGES,
        environment="Python 3.13 on Linux x86_64",
    ),
    "slim_wheel": replace(
        SLIMMED,
        removed=tuple(FlaggedFile(path, Category.TESTS, 10, 10) for path in MANY),
        skipped=tuple(SkippedFile(path, "it is old") for path in MANY),
        reads_docstrings=tuple(MANY),
    ),
    "diagnose_wheel": replace(
        DIAGNOSIS,
        needs=tuple(Need(Item(path), Problem("x" * 201)) for path in MANY),
        not_importable=tuple(MANY),
    ),
}
NOTHING = Diagnosis((), (), DRY, 4000, ())
SHORT = {
    "inspect_wheel": Report(WHEEL, 4000, (), ()),
    "measure_dependencies": Dependencies((), (), (), "Python 3.13 on Linux x86_64"),
    "slim_wheel": DRY,
    "diagnose_wheel": Diagnosis((Item("demo/c.py", COMMENTS),), (), DRY, 4000, ()),
}
NORMAL = {
    "inspect_wheel": REPORT,
    "measure_dependencies": DEPENDENCIES,
    "slim_wheel": SLIMMED,
    "diagnose_wheel": DIAGNOSIS,
}

Replace = Callable[..., None]


@pytest.fixture
def replaced(monkeypatch: pytest.MonkeyPatch) -> Replace:
    """Return a function that replaces what would look at a wheel."""

    def replace_functions(**results: object) -> None:
        for name, result in {"measure_wheel": MAKEUP, **results}.items():
            monkeypatch.setattr(cli, name, lambda *_, _result=result, **__: _result)

    return replace_functions


INSPECT = ["inspect", "w", "--dependencies"]
SLIM = ["slim", "w", "--in-place"]
TOTAL = ["check", "w", "--max-size", "3kB", "--max-total-size", "1MB"]


CASES: list[tuple[str, dict[str, object], list[str], int]] = [
    ("inspect", NORMAL, INSPECT, 0),
    ("inspect_markdown", NORMAL, [*INSPECT, "--markdown"], 0),
    ("inspect_json", NORMAL, [*INSPECT, "--json"], 0),
    ("inspect_short", SHORT, INSPECT, 0),
    ("inspect_short_markdown", SHORT, [*INSPECT, "--markdown"], 0),
    ("inspect_long", LONG, INSPECT, 0),
    ("inspect_all", LONG, [*INSPECT, "--all"], 0),
    ("inspect_two", SHORT, ["inspect", "w", "v"], 0),
    ("inspect_two_markdown", SHORT, ["inspect", "w", "v", "--markdown"], 0),
    ("slim", NORMAL, SLIM, 0),
    ("slim_json", NORMAL, [*SLIM, "--json"], 0),
    ("slim_short", SHORT, SLIM, 0),
    ("slim_short_json", SHORT, [*SLIM, "--json"], 0),
    ("slim_long", LONG, SLIM, 0),
    ("slim_all", LONG, [*SLIM, "--all"], 0),
    ("slim_two", SHORT, ["slim", "w", "v", "--in-place"], 0),
    ("diagnose", NORMAL, ["diagnose", "w"], 0),
    ("diagnose_json", NORMAL, ["diagnose", "w", "--json"], 0),
    ("diagnose_short", SHORT, ["diagnose", "w"], 0),
    ("diagnose_short_json", SHORT, ["diagnose", "w", "--json"], 0),
    ("diagnose_long", LONG, ["diagnose", "w"], 0),
    ("diagnose_nothing", {"diagnose_wheel": NOTHING}, ["diagnose", "w"], 0),
    ("diagnose_all", LONG, ["diagnose", "w", "--all"], 0),
    ("check", NORMAL, [*TOTAL, "--exclude-dependencies", "small,typo,other"], 1),
    ("check_long", LONG, [*TOTAL, "--max-total-size", "4kB"], 1),
    ("check_limit", SHORT, ["check", "w", "--max-size", "4kB"], 0),
    ("check_total_limit", SHORT, ["check", "w", "--max-total-size", "4kB"], 0),
]


@pytest.mark.parametrize(("name", "results", "arguments", "code"), CASES)
def test_output(
    name: str,
    results: dict[str, object],
    arguments: list[str],
    code: int,
    replaced: Replace,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Every line is as it was when somebody last read it."""
    replaced(**results)
    assert main(arguments) == code
    captured = capsys.readouterr()
    assert captured.err == ""
    path = OUTPUT / f"{name}.txt"
    if "UPDATE_EXAMPLES" in os.environ:
        path.write_text(captured.out, encoding="utf-8", newline="\n")
    assert captured.out == path.read_text(encoding="utf-8")


def test_every_output_is_used() -> None:
    """A file without a test is not worth keeping."""
    assert {path.stem for path in OUTPUT.iterdir()} == {name for name, *_ in CASES}


@pytest.mark.parametrize(
    ("result", "code", "expected"),
    [
        (Verification(("a",), (), ()), 0, "Compared 1 module: no differences.\n"),
        (
            Verification(("a", "b"), ("c", "d"), (Difference("a", "lost\nx"),)),
            1,
            "a: lost\\nx\nNot compared, because the original can't be imported here: "
            "c, d\nCompared 2 modules: 1 changed.\n",
        ),
        (Verification((), (), ()), 2, "Compared 0 modules: no differences.\n"),
    ],
)
def test_verify(
    result: Verification,
    code: int,
    expected: str,
    replaced: Replace,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A comparison of nothing is not a success."""
    replaced(verify_wheel=result)
    assert main(["verify", "a", "b"]) == code
    captured = capsys.readouterr()
    assert captured.out == expected
    assert ("could be compared" in captured.err) == (code == 2)


def test_settings_are_passed_on(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Everything that is measured uses the same settings."""
    seen: list[Settings] = []

    def fake(result: object) -> Callable[..., object]:
        def measure(_: str, settings: Settings) -> object:
            seen.append(settings)
            return result

        return measure

    monkeypatch.setattr(cli, "inspect_wheel", fake(REPORT))
    monkeypatch.setattr(cli, "measure_wheel", fake(MAKEUP))
    assert main(["inspect", "w", "--keep", "a"]) == 0
    assert main(["check", "w", "--keep", "a", "--max-size", "1kB"]) == 1
    assert [settings.keep for settings in seen] == [("a",)] * 4
    assert capsys.readouterr().err == ""


def test_printable() -> None:
    """A backslash is shown once, since it is not a danger."""
    assert _printable("a\\b\n") == "a\\b\\n"


def test_diagnose_shows_progress(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Only on a terminal, and next to the report instead of in it."""

    def fake(*_: object, on_need: Callable[[Need], None] | None) -> Diagnosis:
        if on_need is not None:
            for need in NEEDS[:3]:
                on_need(need)
        return DIAGNOSIS

    monkeypatch.setattr(cli, "diagnose_wheel", fake)
    assert main(["diagnose", "w"]) == 0
    assert capsys.readouterr().err == ""
    monkeypatch.setattr("sys.stderr.isatty", lambda: True)
    assert main(["diagnose", "w"]) == 0
    assert capsys.readouterr().err.splitlines() == [
        "Needed: demo/x.csv",
        "Needed: demo/c.py (comments)",
        "Needed: demo/c.py:3 f",
    ]


@pytest.mark.parametrize(
    ("size", "text"),
    [
        (0, "0 B"),
        (999, "999 B"),
        (1000, "1.0 kB"),
        (999_949, "999.9 kB"),
        (999_950, "1.0 MB"),
        (2_340_000_000, "2.3 GB"),
    ],
)
def test_format_size(size: int, text: str) -> None:
    """The unit changes where the number would get a fourth digit."""
    assert _format_size(size) == text


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (OSError("no reason"), "slimify: no reason\n"),
        (OSError(5, "Broken"), "slimify: Broken\n"),
        (OSError(5, "Broken", "a\nb"), "slimify: a\\nb: Broken\n"),
    ],
)
def test_errors_of_the_system(
    error: OSError,
    message: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The message has everything that is known, on one line."""

    def fail(*_: object) -> None:
        raise error

    monkeypatch.setattr(cli, "verify_wheel", fail)
    assert main(["verify", "a", "b"]) == 2
    assert capsys.readouterr().err == message
