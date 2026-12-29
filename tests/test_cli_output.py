"""Tests for what the commands print.

The reports are made by hand, so these tests are fast. They check what a script or a
reader depends on, and not every word.
"""

import json
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path, PurePosixPath
from typing import cast

import pytest

from slimify import cli
from slimify.cli import main
from slimify.dependencies import Dependencies, DirectDependency, Package
from slimify.diagnosis import Diagnosis, Need, Problem
from slimify.inspection import Category, FlaggedFile, Report
from slimify.makeup import Kind, LargeFile, Makeup, Part
from slimify.slimming import (
    COMMENTS,
    ChangedFile,
    Item,
    SkippedFile,
    SlimReport,
)
from slimify.verification import Difference, Verification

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
NEEDS = (
    Need(Item("demo/x.csv"), Problem("lost y", "demo.a")),
    Need(Item("demo/c.py", COMMENTS), Problem("x" * 201)),
    Need(Item("demo/c.py", 3, "f"), IN_MODULE),
    Need(Item("demo/c.py", 9, "A.g"), IN_MODULE),
    Need(Item("demo/d.py", 1, "the module"), Problem("'NoneType' has no split")),
    Need(Item("demo/d.py", 5, "h"), Problem("FAILED test_h")),
)
DIAGNOSIS = Diagnosis(
    tried=(*(need.item for need in NEEDS), Item("demo/y.csv")),
    needs=NEEDS,
    report=SLIMMED,
    size_without_needs=2900,
    not_importable=("demo.broken",),
)

Replace = Callable[..., None]


@pytest.fixture
def replaced(monkeypatch: pytest.MonkeyPatch) -> Replace:
    """Return a function that replaces what would look at a wheel."""

    def replace_functions(**results: object) -> None:
        for name, result in {"measure_wheel": MAKEUP, **results}.items():
            monkeypatch.setattr(cli, name, lambda *_, _result=result, **__: _result)

    return replace_functions


@pytest.fixture
def run(
    replaced: Replace, capsys: pytest.CaptureFixture[str]
) -> Callable[..., list[str]]:
    """Return a function that runs a command on made-up results, and gives its lines."""

    def run_command(
        results: dict[str, object], *arguments: str, code: int = 0
    ) -> list[str]:
        replaced(**results)
        assert main(arguments) == code
        captured = capsys.readouterr()
        assert captured.err == ""
        return captured.out.splitlines()

    return run_command


Run = Callable[..., list[str]]


def test_json_of_inspect(run: Run) -> None:
    """Scripts read this, so a key can't change or disappear."""
    results = {"inspect_wheel": REPORT, "measure_dependencies": DEPENDENCIES}
    lines = run(results, "inspect", "w", "--dependencies", "--json")
    assert lines[2] == '    "wheel": "dist/demo.whl",'
    (result,) = json.loads("\n".join(lines))
    assert result.pop("flagged")[0] == {
        "path": "demo/tests/a.py",
        "category": "tests",
        "size": 900,
        "savings": 400,
    }
    assert result.pop("parts")[0] == {
        "kind": "code",
        "size": 3000,
        "installed_size": 9000,
        "files": 2,
    }
    assert result.pop("largest")[1] == {
        "path": "demo/c.py",
        "size": 500,
        "installed_size": 1000,
    }
    big = {"name": "big", "version": "2.0"}
    freed = {"total": 1_500_000, "freed": 1_400_000, "freed_packages": 1}
    dependencies = result.pop("dependencies")
    assert dependencies.pop("packages")[0] == {
        **big,
        "size": 1_500_000,
        "needed_by": ["demo", "small"],
    }
    assert dependencies == {
        "environment": "Python 3.13 on Linux x86_64",
        "size": 1_501_000,
        "direct": [{**big, **freed}],
    }
    assert result == {
        "wheel": "dist/demo.whl",
        "size": 4000,
        "savings": 520,
        "savings_percent": 13.0,
        "in_use": ["demo/docs.py"],
        "installed_size": 12_000,
    }


def test_json_of_slim(run: Run) -> None:
    """Scripts read this, so a key can't change or disappear."""
    report = replace(SLIMMED, size=3000, new_size=2000)
    lines = run({"slim_wheel": report}, "slim", "w", "--in-place", "--json")
    assert lines[2] == '    "wheel": "dist/demo.whl",'
    assert json.loads("\n".join(lines)) == [
        {
            "wheel": "dist/demo.whl",
            "output": "out/demo.whl",
            "size": 3000,
            "new_size": 2000,
            "savings": 1000,
            "savings_percent": 33.33,
            "removed": [
                {"path": "demo/tests/a.py", "category": "tests", "size": 900},
                {"path": "demo/tests/b.py", "category": "tests", "size": 50},
            ],
            "changed": [
                {"path": "demo/a.py", "size": 800, "new_size": 500},
                {"path": "demo/b.py", "size": 90, "new_size": 80},
            ],
            "skipped": [{"path": "demo/old.py", "reason": "it is old"}],
            "reads_docstrings": ["demo/help.py"],
        }
    ]


def test_json_of_diagnose(run: Run) -> None:
    """Scripts read this, so a key can't change or disappear."""
    report = replace(SLIMMED, size=3000, new_size=2000)
    diagnosis = replace(DIAGNOSIS, report=report)
    lines = run({"diagnose_wheel": diagnosis}, "diagnose", "w", "--json")
    assert lines[1] == '  "wheel": "dist/demo.whl",'
    result = json.loads("\n".join(lines))
    file, comments, docstring, *_ = result.pop("needs")
    assert docstring.pop("tip").startswith("the text of these docstrings")
    assert docstring == {
        "path": "demo/c.py",
        "kind": "docstring",
        "line": 3,
        "name": "f",
        "problem": {
            "message": "Error: \n no",
            "module": "demo.a",
            "path": "demo/a.py",
            "line": 7,
            "code": "f(x)",
        },
    }
    assert (file["kind"], file["line"], file["name"]) == ("file", None, None)
    assert file["problem"]["code"] is None
    assert (comments["kind"], comments["line"]) == ("comments", None)
    assert result == {
        "wheel": "dist/demo.whl",
        "output": "out/demo.whl",
        "size": 3000,
        "new_size": 2000,
        "savings_percent": 33.33,
        "size_without_needs": 2900,
        "tried": 7,
        "not_importable": ["demo.broken"],
    }


def test_json_of_a_dry_run(run: Run) -> None:
    """Nothing was written, so there is no output."""
    results = {"slim_wheel": DRY, "diagnose_wheel": replace(DIAGNOSIS, report=DRY)}
    (slimmed,) = json.loads("".join(run(results, "slim", "w", "--dry-run", "--json")))
    diagnosed = json.loads("".join(run(results, "diagnose", "w", "--json")))
    assert (slimmed["output"], diagnosed["output"]) == (None, None)


def test_diagnose_groups_what_breaks_at_the_same_place(run: Run) -> None:
    """One change there solves all of it."""
    lines = run({"diagnose_wheel": DIAGNOSIS}, "diagnose", "w")
    assert [line for line in lines if " needs " in line and "Tip" not in line] == [
        "import demo.a needs 1 file:",
        "The command needs the comments of 1 file:",
        "demo/a.py:7 needs 2 docstrings:",
        "The command needs 1 docstring:",
        "The command needs 1 docstring:",
    ]
    tips = "\n".join(line for line in lines if line.startswith("Tip: "))
    assert "allow for a missing docstring there" in tips
    assert "if only a test needs these docstrings, change the test" in tips


def test_warnings_are_shown(run: Run) -> None:
    """The reports name what slimify is not sure about."""
    results = {"inspect_wheel": REPORT, "slim_wheel": SLIMMED}
    lines = run(results, "inspect", "w")
    assert any(line.startswith("Not counted: 1 file with such") for line in lines)
    assert "  demo/help.py" in run(results, "slim", "w", "--in-place")
    assert "Nothing to remove." in run({"slim_wheel": DRY}, "slim", "w", "--dry-run")


def test_long_lists_are_shortened(run: Run) -> None:
    """A list shows ten of twelve lines, unless you ask for all."""
    skipped = tuple(SkippedFile(f"{n}.py", "it is old") for n in range(12))
    results = {"slim_wheel": replace(SLIMMED, skipped=skipped)}
    command = ["slim", "w", "--in-place"]
    assert "  and 2 more (use --all to list them)" in run(results, *command)
    assert "  11.py: it is old" in run(results, *command, "--all")


@pytest.mark.parametrize(
    ("result", "code", "expected"),
    [
        (Verification(("a",), (), ()), 0, "Compared 1 module: no differences.\n"),
        (
            Verification(("a", "b"), ("c", "d"), (Difference("a", "lost\nx"),)),
            1,
            (
                "a: lost\\nx\nNot compared, because the original can't be imported "
                "here: c, d\nCompared 2 modules: 1 changed.\n"
            ),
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
