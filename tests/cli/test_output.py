"""Tests for what the commands print.

The reports are made by hand, so these tests are fast. They check what a script or a
reader depends on, and not every word.
"""

import json
from collections.abc import Callable, Mapping
from dataclasses import replace
from pathlib import Path, PurePosixPath
from typing import cast

import pytest

from slimify import cli
from slimify._terminal import COLOR, green, plain, red, yellow
from slimify.cli import main
from slimify.comparison import Comparison, FileChange, PartChange
from slimify.dependencies import Dependencies, DirectDependency, Package
from slimify.diagnosis import Diagnosis, Need, Problem
from slimify.inspection import BuildAdvice, Category, FlaggedFile, Report
from slimify.makeup import Copies, FileWithSymbols, Kind, LargeFile, Makeup, Part
from slimify.slimming import (
    CODE,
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
REPORT = Report(
    WHEEL, 4000, FLAGGED, ("demo/docs.py",), (), BuildAdvice("demo 1", None)
)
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
    symbols=(),
    copies=(),
    narrower=(),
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
    unmatched=(),
    automatic=(),
)
DRY = SlimReport(WHEEL, None, 4000, 4000, (), (), (), (), (), ())
IN_MODULE = Problem("Error: \n no", "demo.a", "demo/a.py", 7, "f(x)")
NEEDS = (
    Need(Item("demo/x.csv"), Problem("lost y", "demo.a")),
    Need(Item("demo/c.py", COMMENTS), Problem("x" * 201)),
    Need(Item("demo/c.py", CODE), Problem("no name")),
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
COMPARISON = Comparison(
    before=WHEEL,
    after=SLIMMED_WHEEL,
    size=4000,
    new_size=5000,
    parts=(PartChange(Kind.CODE, 3000, 4100), PartChange(Kind.DATA, 500, 400)),
    files=(FileChange("demo/a.py", None, 1100), FileChange("demo/b.txt", 100, None)),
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


class TestAdviceAboutCompiledCode:
    """Slimify leaves compiled code alone, and says what a better build could save."""

    FOUND = replace(
        MAKEUP,
        symbols=(FileWithSymbols("demo/a.so", 40, 90),),
        copies=(Copies(("demo/b.so", "demo/b.so.1"), 40, 90),),
    )

    def test_names_the_files_and_what_to_do(
        self, run: Run, subtests: pytest.Subtests
    ) -> None:
        """The size alone doesn't tell a maintainer where to look."""
        results = {"inspect_wheel": REPORT, "measure_wheel": self.FOUND}
        lines = run(results, "inspect", "w")
        with subtests.test("symbols"):
            start = lines.index("Symbols for debuggers: 40 B (1.0%)")
            assert lines[start + 1].split() == ["40", "B", "demo/a.so"]
            assert "/guides/compiled/#leave-out-symbols" in lines[start + 2]
        with subtests.test("copies"):
            start = lines.index("Copies of a file: 40 B (1.0%)")
            assert lines[start + 1].endswith("demo/b.so = demo/b.so.1")
            assert "/guides/compiled/#keep-one-of-each-file" in lines[start + 2]

    def test_is_in_the_summary_on_github_too(
        self, run: Run, subtests: pytest.Subtests
    ) -> None:
        """There, a sentence with a link is enough."""
        results = {"inspect_wheel": REPORT, "measure_wheel": self.FOUND}
        text = "\n".join(run(results, "inspect", "w", "--markdown"))
        for title in ("Symbols for debuggers", "Copies of a file"):
            with subtests.test(title):
                assert f"{title} take 40 B (1.0%). [What to do about it](" in text

    @pytest.mark.parametrize(
        ("options", "shown"),
        [
            pytest.param([], False, id="hidden by default"),
            pytest.param(["--markdown"], False, id="hidden in the summary"),
            pytest.param(["--all"], True, id="shown on request"),
        ],
    )
    def test_is_not_given_for_less_than_a_percent(
        self, run: Run, options: list[str], *, shown: bool
    ) -> None:
        """Changing a build for that is hardly worth the trouble."""
        found = replace(self.FOUND, size=4001)
        results = {"inspect_wheel": REPORT, "measure_wheel": found}
        text = "\n".join(run(results, "inspect", "w", *options))
        for title in ("Symbols for debuggers", "Copies of a file"):
            assert (title in text) == shown, f"{title!r} is wrong in:\n{text}"


class TestJson:
    """Scripts read this, so a key can't change or disappear."""

    def test_of_inspect(self, run: Run, subtests: pytest.Subtests) -> None:
        """It has the wheel, its parts, its dependencies and what can go."""
        results = {"inspect_wheel": REPORT, "measure_dependencies": DEPENDENCIES}
        lines = run(results, "inspect", "w", "--dependencies", "--json")
        with subtests.test("people can read it too"):
            assert lines[2] == '    "wheel": "dist/demo.whl",'
        (result,) = json.loads("\n".join(lines))
        flagged, parts, largest, dependencies = (
            result.pop(key) for key in ("flagged", "parts", "largest", "dependencies")
        )
        with subtests.test("unnecessary file"):
            assert flagged[0] == {
                "path": "demo/tests/a.py",
                "category": "tests",
                "size": 900,
                "savings": 400,
            }
        with subtests.test("part"):
            assert parts[0] == {
                "kind": "code",
                "size": 3000,
                "installed_size": 9000,
                "files": 2,
            }
        with subtests.test("large file"):
            assert largest[1] == {
                "path": "demo/c.py",
                "size": 500,
                "installed_size": 1000,
            }
        big = {"name": "big", "version": "2.0"}
        freed = {"total": 1_500_000, "freed": 1_400_000, "freed_packages": 1}
        with subtests.test("dependency"):
            assert dependencies.pop("packages")[0] == {
                **big,
                "size": 1_500_000,
                "needed_by": ["demo", "small"],
            }
        with subtests.test("all dependencies"):
            assert dependencies == {
                "environment": "Python 3.13 on Linux x86_64",
                "size": 1_501_000,
                "direct": [{**big, **freed}],
            }
        with subtests.test("wheel"):
            assert result == {
                "wheel": "dist/demo.whl",
                "size": 4000,
                "savings": 520,
                "savings_percent": 13.0,
                "in_use": ["demo/docs.py"],
                "unmatched": [],
                "advice": {"generator": "demo 1", "settings": None},
                "installed_size": 12_000,
                "symbols": [],
                "copies": [],
                "narrower": [],
            }

    def test_of_slim(self, run: Run) -> None:
        """It names every file that is different, and why others are not."""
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
                    {
                        "path": "demo/tests/a.py",
                        "category": "tests",
                        "size": 900,
                        "savings": 400,
                    },
                    {
                        "path": "demo/tests/b.py",
                        "category": "tests",
                        "size": 50,
                        "savings": 100,
                    },
                ],
                "changed": [
                    {"path": "demo/a.py", "size": 800, "new_size": 500},
                    {"path": "demo/b.py", "size": 90, "new_size": 80},
                ],
                "skipped": [{"path": "demo/old.py", "reason": "it is old"}],
                "reads_docstrings": ["demo/help.py"],
                "unmatched": [],
                "automatic": [],
            }
        ]

    def test_of_diagnose(self, run: Run, subtests: pytest.Subtests) -> None:
        """It says what is needed, by which module, and what to do about it."""
        report = replace(SLIMMED, size=3000, new_size=2000)
        diagnosis = replace(DIAGNOSIS, report=report)
        lines = run({"diagnose_wheel": diagnosis}, "diagnose", "w", "--json")
        with subtests.test("people can read it too"):
            assert lines[1] == '  "wheel": "dist/demo.whl",'
        result = json.loads("\n".join(lines))
        file, comments, code, docstring, *_ = result.pop("needs")
        with subtests.test("needed docstring"):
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
        with subtests.test("needed file"):
            assert (file["kind"], file["line"], file["name"]) == ("file", None, None)
            assert file["problem"]["code"] is None
        with subtests.test("needed comments"):
            assert (comments["kind"], comments["line"]) == ("comments", None)
        with subtests.test("needed code"):
            assert (code["kind"], code["line"]) == ("code", None)
        with subtests.test("wheel"):
            assert result == {
                "wheel": "dist/demo.whl",
                "output": "out/demo.whl",
                "size": 3000,
                "new_size": 2000,
                "savings_percent": 33.33,
                "size_without_needs": 2900,
                "tried": 8,
                "not_importable": ["demo.broken"],
            }

    def test_of_a_dry_run(self, run: Run) -> None:
        """Nothing was written, so there is no output."""
        results = {"slim_wheel": DRY, "diagnose_wheel": replace(DIAGNOSIS, report=DRY)}
        (slimmed,) = json.loads(
            "".join(run(results, "slim", "w", "--dry-run", "--json"))
        )
        diagnosed = json.loads("".join(run(results, "diagnose", "w", "--json")))
        assert (slimmed["output"], diagnosed["output"]) == (None, None)


class TestText:
    """People read this, so it says what matters and leaves out the rest."""

    def test_shows_what_slimify_is_not_sure_about(
        self, run: Run, subtests: pytest.Subtests
    ) -> None:
        """A person has to look at these."""
        results = {"inspect_wheel": REPORT, "slim_wheel": SLIMMED}
        with subtests.test("files with a name like a test that are in use"):
            text = "\n".join(run(results, "inspect", "w"))
            assert "\nNot counted: 1 file with such" in text
        with subtests.test("modules that read docstrings"):
            assert "  demo/help.py" in run(results, "slim", "w", "--in-place")

    def test_says_when_there_is_nothing_to_remove(self, run: Run) -> None:
        """An empty report could also mean that something went wrong."""
        lines = run({"slim_wheel": DRY}, "slim", "w", "--dry-run")
        assert "Nothing to remove." in lines

    def test_shortens_long_lists(self, run: Run, subtests: pytest.Subtests) -> None:
        """The rest would hide what is at the top."""
        skipped = tuple(SkippedFile(f"{n}.py", "it is old") for n in range(12))
        results = {"slim_wheel": replace(SLIMMED, skipped=skipped)}
        command = ["slim", "w", "--in-place"]
        with subtests.test("ten of twelve lines"):
            assert "  and 2 more (use --all to list them)" in run(results, *command)
        with subtests.test("--all"):
            assert "  11.py: it is old" in run(results, *command, "--all")


class TestVerify:
    """The text and the exit code tell the same."""

    @pytest.mark.parametrize(
        ("result", "code", "expected"),
        [
            pytest.param(
                Verification(("a",), (), ()),
                0,
                "Compared 1 module: no differences.\n",
                id="no differences",
            ),
            pytest.param(
                Verification(("a", "b"), ("c", "d"), (Difference("a", "lost\nx"),)),
                1,
                (
                    "a: lost\\nx\nNot compared, because the original can't be imported "
                    "here: c, d\nCompared 2 modules: 1 changed.\n"
                ),
                id="a difference",
            ),
            pytest.param(
                Verification((), (), ()),
                2,
                "Compared 0 modules: no differences.\n",
                id="nothing to compare",
            ),
        ],
    )
    def test_says_how_many_modules_differ(
        self,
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
        assert ("could be compared" in captured.err) == (code == 2), captured.err


class TestDiagnose:
    """Finding what is needed takes long, and the result can be long too."""

    def test_groups_what_breaks_at_the_same_place(self, run: Run) -> None:
        """One change there solves all of it."""
        lines = run({"diagnose_wheel": DIAGNOSIS}, "diagnose", "w")
        assert [line for line in lines if " needs " in line and "Tip" not in line] == [
            "import demo.a needs 1 file:",
            "The command needs the comments of 1 file:",
            "The command needs some code of 1 file:",
            "demo/a.py:7 needs 2 docstrings:",
            "The command needs 1 docstring:",
            "The command needs 1 docstring:",
        ]
        tips = "\n".join(line for line in lines if line.startswith("Tip: "))
        assert "allow for a missing docstring there" in tips
        assert "if only a test needs these docstrings, change the test" in tips

    def test_shows_progress_on_a_terminal(
        self,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
        subtests: pytest.Subtests,
    ) -> None:
        """It is next to the report instead of in it, so the report can go to a file."""

        def fake(*_: object, on_need: Callable[[Need], None]) -> Diagnosis:
            for need in NEEDS[:4]:
                on_need(need)
            return DIAGNOSIS

        monkeypatch.setattr(cli, "diagnose_wheel", fake)
        with subtests.test("not in the log of a build"):
            assert main(["diagnose", "w"]) == 0
            assert capsys.readouterr().err == ""
        monkeypatch.setattr(cli, "is_terminal", lambda _: True)
        with subtests.test("not next to the log, which says the same"):
            assert main(["diagnose", "w", "--verbose"]) == 0
            assert "Needed:" not in capsys.readouterr().err
        with subtests.test("on a terminal"):
            assert main(["diagnose", "w"]) == 0
            assert capsys.readouterr().err.splitlines() == [
                "Needed: demo/x.csv",
                "Needed: demo/c.py (comments)",
                "Needed: demo/c.py (code)",
                "Needed: demo/c.py:3 f",
            ]


class TestColors:
    """They help to find the important part, and are only for people."""

    REPORTS: Mapping[str, object] = {
        "inspect_wheel": REPORT,
        "measure_dependencies": DEPENDENCIES,
        "slim_wheel": SLIMMED,
        "diagnose_wheel": DIAGNOSIS,
        "compare_wheels": COMPARISON,
        "verify_wheel": Verification(("demo",), ("x",), (Difference("demo", "no"),)),
    }

    @pytest.mark.parametrize(
        ("command", "important"),
        [
            pytest.param(
                "inspect w --dependencies", green("520 B (13.0%)"), id="inspect"
            ),
            pytest.param("slim w --dry-run", green("25.0% smaller"), id="slim"),
            pytest.param("check w", "\x1b[31m3 files to remove", id="check"),
            pytest.param("compare a b", yellow("1.0 kB (25.0%) larger"), id="compare"),
            pytest.param("verify a b", red("1 changed"), id="verify"),
            pytest.param("diagnose w", yellow("Problem:"), id="diagnose"),
        ],
    )
    def test_only_add_to_the_text(
        self,
        command: str,
        important: str,
        replaced: Replace,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
        subtests: pytest.Subtests,
    ) -> None:
        """Whoever can't see them misses nothing."""
        replaced(**self.REPORTS)
        main(command.split())
        without = capsys.readouterr().out
        monkeypatch.setenv("FORCE_COLOR", "1")
        main(command.split())
        colored = capsys.readouterr().out
        with subtests.test("the result stands out"):
            assert important in colored
        with subtests.test("the text is the same"):
            assert without == plain(colored)

    @pytest.mark.parametrize(
        "command",
        ["inspect w --json", "inspect w --markdown", "slim w --dry-run --json"],
    )
    def test_are_not_in_what_programs_read(
        self,
        command: str,
        replaced: Replace,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Not even if someone forces them for every program."""
        monkeypatch.setenv("FORCE_COLOR", "1")
        replaced(**self.REPORTS)
        assert main(command.split()) == 0
        assert "\x1b" not in capsys.readouterr().out

    def test_bars_leave_room_for_the_longest_title(
        self,
        replaced: Replace,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """A line that wraps in a window of 80 columns is hard to read."""
        monkeypatch.setenv("FORCE_COLOR", "1")
        docs = Part(Category.DOCS, 4000, 4000, 1)
        replaced(inspect_wheel=REPORT, measure_wheel=replace(MAKEUP, parts=(docs,)))
        assert main(["inspect", "w"]) == 0
        [line] = [
            COLOR.sub("", line)
            for line in capsys.readouterr().out.splitlines()
            if "Documentation, examples and benchmarks (unnecessary)" in line
        ]
        assert len(line) == 80, line


class TestAdvice:
    """Every report on unnecessary files says how to leave them out of the build."""

    SETTINGS = '[tool.demo]\nexclude = ["demo/tests"]'
    KNOWN = replace(REPORT, advice=BuildAdvice("demo 1", SETTINGS))
    LONG = replace(REPORT, advice=BuildAdvice("demo 1", "\n".join(["#"] * 15)))

    @pytest.mark.parametrize(("command", "code"), [("inspect", 0), ("check", 1)])
    def test_can_be_copied(self, run: Run, command: str, code: int) -> None:
        """The settings have nothing in front of them."""
        lines = run({"inspect_wheel": self.KNOWN}, command, "w", code=code)
        assert lines[-4:] == [
            "To leave this out of the build, add this to pyproject.toml:",
            "",
            *self.SETTINGS.splitlines(),
        ]

    def test_is_a_code_block_in_markdown(self, run: Run) -> None:
        """GitHub then shows a button to copy it."""
        lines = run({"inspect_wheel": self.KNOWN}, "inspect", "w", "--markdown")
        assert lines[-4:] == ["```toml", *self.SETTINGS.splitlines(), "```"]

    @pytest.mark.parametrize(("command", "code"), [("inspect", 0), ("check", 1)])
    def test_links_to_the_guide_when_unsure(
        self, run: Run, command: str, code: int
    ) -> None:
        """The guide has an example for backends that slimify has no settings for."""
        lines = run({"inspect_wheel": REPORT}, command, "w", code=code)
        assert lines[-1].startswith("To leave this out of the build, see https://")

    def test_is_shown_whole_or_not_at_all(
        self, run: Run, subtests: pytest.Subtests
    ) -> None:
        """Someone could copy the first half of a setting without noticing."""
        results = {"inspect_wheel": self.LONG}
        with subtests.test("short report"):
            last = run(results, "inspect", "w")[-1]
            assert last.endswith("use --all to show 15 lines of settings.")
        with subtests.test("everything"):
            assert run(results, "inspect", "w", "--all")[-15:] == ["#"] * 15
