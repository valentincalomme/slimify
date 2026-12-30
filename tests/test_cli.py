"""Tests for the command line interface."""

import contextlib
import json
import runpy
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

import pytest

from slimify import __version__
from slimify.badge import badge_json, badge_markdown
from slimify.cli import main
from tests.conftest import MakeWheel
from tests.demo import WHEEL_NAME, build_package, build_wheel

FILES = {
    "demo/__init__.py": "",
    **{f"demo/tests/test_{n:02}.py": "def test(): ..." for n in range(12)},
}


class Result(NamedTuple):
    """What a command leaves behind."""

    code: int
    out: str
    err: str


Slimify = Callable[..., Result]


@pytest.fixture
def slimify(capsys: pytest.CaptureFixture[str]) -> Slimify:
    """Return a function that runs slimify with these arguments."""

    def run(*arguments: str | Path) -> Result:
        capsys.readouterr()
        code = main([str(argument) for argument in arguments])
        return Result(code, *capsys.readouterr())

    return run


@pytest.fixture
def wheel(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Build the example wheel, and work in the directory that has `dist`."""
    monkeypatch.chdir(tmp_path)
    return build_wheel(Path("dist"))


@pytest.fixture
def index(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Return a directory where pip finds packages, and nowhere else."""
    monkeypatch.setenv("PIP_NO_INDEX", "1")
    monkeypatch.setenv("PIP_FIND_LINKS", str(tmp_path / "index"))
    return tmp_path / "index"


class TestCommandLine:
    """Scripts and people rely on the same messages and exit codes everywhere."""

    @pytest.mark.parametrize(
        "arguments",
        [pytest.param([], id="missing"), pytest.param(["nothing"], id="unknown")],
    )
    def test_needs_a_command(
        self, arguments: list[str], capsys: pytest.CaptureFixture[str]
    ) -> None:
        """The error shows how to use slimify, and names what is wrong."""
        with pytest.raises(SystemExit) as error:
            main(arguments)
        assert error.value.code == 2
        message = capsys.readouterr().err
        assert message.startswith("usage: slimify [-h]")
        assert "command" in message.splitlines()[-1]

    def test_prints_its_version(self, capsys: pytest.CaptureFixture[str]) -> None:
        """Only the number, so that a script can use it."""
        with pytest.raises(SystemExit) as error:
            main(["--version"])
        assert error.value.code == 0
        assert capsys.readouterr().out == f"{__version__}\n"

    def test_runs_as_a_module(self) -> None:
        """`python -m slimify` works where the command is not on the path."""
        command = [sys.executable, "-m", "slimify", "--version"]
        result = subprocess.run(command, capture_output=True, text=True, check=True)
        assert result.stdout.strip() == __version__

    @pytest.mark.parametrize(
        ("name", "runs"),
        [
            pytest.param("__main__", 1, id="as a script"),
            pytest.param("other", 0, id="as an import"),
        ],
    )
    def test_module_only_runs_as_a_script(
        self, name: str, runs: int, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Importing it does nothing, and the exit code is passed on."""
        calls: list[int] = []

        def fake() -> int:
            calls.append(1)
            return 3

        monkeypatch.setattr("slimify.cli.main", fake)
        with contextlib.suppress(SystemExit) if not runs else pytest.raises(SystemExit):
            runpy.run_module("slimify.__main__", run_name=name)
        assert len(calls) == runs, "the number of times that slimify ran"

    @pytest.mark.parametrize(
        "command",
        [
            ["slim", "no.whl", "--dry-run"],
            ["check", "no.whl"],
            ["verify", f"dist/{WHEEL_NAME}", "no.whl"],
            ["badge", "no.whl"],
            ["inspect", f"dist/{WHEEL_NAME}", "--config", "no.toml"],
        ],
        ids=" ".join,
    )
    @pytest.mark.usefixtures("wheel")
    def test_names_a_missing_file(self, command: list[str], slimify: Slimify) -> None:
        """No command shows a traceback for a wrong name."""
        result = slimify(*command)
        assert result.code == 2
        assert result.err.startswith("slimify: no.")
        assert "No such file" in result.err

    def test_reads_the_settings_of_the_project(
        self,
        wheel: Path,
        slimify: Slimify,
        monkeypatch: pytest.MonkeyPatch,
        subtests: pytest.Subtests,
    ) -> None:
        """An option wins over the environment, which wins over the file."""
        file = Path("slimify.toml")
        file.write_text('keep = ["greetings/tests"]', encoding="utf-8")
        with subtests.test("file"):
            assert slimify("check", wheel).code == 0
        with subtests.test("option instead of the file"):
            assert slimify("check", wheel, "--keep", "nothing").code == 1
        monkeypatch.setenv("SLIMIFY_MAX_SIZE", "1kB")
        with subtests.test("environment"):
            assert slimify("check", wheel).code == 1
        with subtests.test("option instead of the environment"):
            assert slimify("check", wheel, "--max-size", "1MB").code == 0

    def test_explains_a_mistake_in_the_settings(
        self, wheel: Path, slimify: Slimify
    ) -> None:
        """The message names the file, since there are several places to look."""
        Path("slimify.toml").write_text("keep = 1", encoding="utf-8")
        result = slimify("inspect", wheel)
        assert result.code == 2
        assert "slimify.toml: keep: expected a list" in result.err


class TestInspect:
    """`slimify inspect` shows what a wheel is made of, and what it could lose."""

    def test_lists_files_and_savings(
        self, make_wheel: MakeWheel, slimify: Slimify, subtests: pytest.Subtests
    ) -> None:
        """The report shows the largest files and sums up the rest."""
        result = slimify("inspect", make_wheel(FILES))
        assert result.code == 0
        with subtests.test("the wheel and its size"):
            assert result.out.startswith("demo-1.0-py3-none-any.whl (")
        with subtests.test("how many files there are of a kind"):
            assert "Tests: 12 files" in result.out
        with subtests.test("ten files at most"):
            assert "demo/tests/test_09.py" in result.out
            assert "demo/tests/test_10.py" not in result.out
            assert "in 2 more (use --all to list them)" in result.out
        with subtests.test("what removing them saves"):
            assert "Without 12 files, the wheel would be about" in result.out

    def test_all_lists_every_file(
        self, make_wheel: MakeWheel, slimify: Slimify
    ) -> None:
        """With --all, nothing is summed up."""
        result = slimify("inspect", "--all", make_wheel(FILES))
        assert result.code == 0
        tests = [path for path in FILES if "tests" in path]
        assert [path for path in tests if path not in result.out] == []
        assert "more" not in result.out

    def test_says_when_a_wheel_is_tidy(
        self, make_wheel: MakeWheel, slimify: Slimify
    ) -> None:
        """An empty list could also mean that something went wrong."""
        result = slimify("inspect", make_wheel({"demo/__init__.py": ""}))
        assert result.code == 0
        assert "No unnecessary files found." in result.out

    def test_json_is_complete(
        self, make_wheel: MakeWheel, slimify: Slimify, subtests: pytest.Subtests
    ) -> None:
        """Unlike the text, it holds every file and exact sizes."""
        wheel = make_wheel(FILES)
        result = slimify("inspect", "--json", wheel)
        assert result.code == 0
        [report] = json.loads(result.out)
        with subtests.test("the wheel"):
            assert report["wheel"] == str(wheel)
            assert report["size"] == wheel.stat().st_size
        with subtests.test("every file"):
            assert len(report["flagged"]) == 12
            assert report["flagged"][0]["category"] == "tests"
        with subtests.test("savings add up"):
            assert report["savings"] == sum(f["savings"] for f in report["flagged"])
        with subtests.test("no file is in use"):
            assert report["in_use"] == []

    def test_json_has_the_makeup(
        self, wheel: Path, slimify: Slimify, subtests: pytest.Subtests
    ) -> None:
        """It tells what the space is used for."""
        result = slimify("inspect", wheel, "--json")
        assert result.code == 0
        [report] = json.loads(result.out)
        with subtests.test("the parts add up to the wheel"):
            assert sum(part["size"] for part in report["parts"]) == report["size"]
        with subtests.test("code is divided"):
            kinds = {part["kind"] for part in report["parts"]}
            assert kinds >= {"code", "comments", "docstrings", "tests"}
        with subtests.test("largest files"):
            assert len(report["largest"]) == 5

    def test_goes_on_after_a_wheel_that_can_not_be_read(
        self,
        make_wheel: MakeWheel,
        tmp_path: Path,
        slimify: Slimify,
        subtests: pytest.Subtests,
    ) -> None:
        """Every readable wheel is still reported, and the exit code tells."""
        result = slimify("inspect", tmp_path / "missing.whl", make_wheel(FILES))
        assert result.code == 2
        with subtests.test("the missing wheel is named"):
            assert "missing.whl: No such file or directory" in result.err
        with subtests.test("the other one is reported"):
            assert "Tests: 12 files" in result.out

    def test_escapes_control_characters(
        self, make_wheel: MakeWheel, slimify: Slimify
    ) -> None:
        """A file name in a wheel can't send commands to the terminal."""
        wheel = make_wheel({"demo/tests/\x1b[2J\u00e9.txt": ""})
        assert r"demo/tests/\x1b[2J\xe9.txt" in slimify("inspect", wheel).out

    def test_markdown_escapes_file_names(
        self, tmp_path: Path, slimify: Slimify
    ) -> None:
        """The name of a file can't break the table or add a link.

        Windows can't have such a file, but it can have a wheel with one.
        """
        extra = {"greetings/a|b`[x](y).bin": bytes(range(256)) * 90}
        result = slimify("inspect", build_wheel(tmp_path, extra), "--markdown")
        assert result.code == 0
        assert r"| `greetings/a\|b'[x](y).bin` |" in result.out


class TestInspectPackage:
    """`slimify inspect --package` downloads a wheel, so nobody has to."""

    def test_finds_a_package_by_name(self, index: Path, slimify: Slimify) -> None:
        """Users look at packages that they consider adding."""
        build_package(index, "other", 10)
        result = slimify("inspect", "--package", "other")
        assert result.code == 0
        assert "other-1.0-py3-none-any.whl (" in result.out

    @pytest.mark.usefixtures("index")
    def test_says_when_there_is_no_such_package(self, slimify: Slimify) -> None:
        """It is an error like that of a missing file."""
        result = slimify("inspect", "--package", "nope")
        assert result.code == 2
        assert "pip can't find" in result.err

    def test_takes_a_file_or_a_name(self, wheel: Path, slimify: Slimify) -> None:
        """With both, it isn't clear which one is meant."""
        result = slimify("inspect", wheel, "--package", "other")
        assert result.code == 2
        assert "or --package to download one" in result.err


class TestInspectDependencies:
    """`slimify inspect --dependencies` shows what users download in total."""

    @pytest.fixture
    def app(self, tmp_path: Path, index: Path) -> Path:
        """Build a package with one dependency, which only an extra needs."""
        build_package(index, "other", 5000)
        return build_package(tmp_path, "app", 10, ["other; extra == 'more'"])

    def test_leaves_out_extras(self, app: Path, slimify: Slimify) -> None:
        """Most users install a package without them."""
        result = slimify("inspect", app, "--dependencies")
        assert result.code == 0
        assert "No dependencies, for Python 3" in result.out

    def test_shows_them_in_every_kind_of_output(
        self, app: Path, index: Path, slimify: Slimify, subtests: pytest.Subtests
    ) -> None:
        """An extra counts when it is asked for."""
        command = ("inspect", app, "--dependencies", "--extras", "more")
        with subtests.test("text"):
            assert "With 1 dependency, it is" in slimify(*command).out
        with subtests.test("Markdown"):
            assert "| `other 1.0` | 5" in slimify(*command, "--markdown").out
        with subtests.test("JSON"):
            result = slimify(*command, "--json")
            assert result.code == 0
            [report] = json.loads(result.out)
            [other] = index.iterdir()
            assert report["dependencies"]["size"] == other.stat().st_size
            assert report["dependencies"]["packages"][0]["needed_by"] == ["app"]

    def test_has_to_be_asked_for(self, app: Path, slimify: Slimify) -> None:
        """Looking them up needs a network, which not every machine has."""
        result = slimify("inspect", app, "--json")
        assert result.code == 0
        assert "dependencies" not in json.loads(result.out)[0]

    @pytest.mark.parametrize(
        ("command", "message"),
        [
            pytest.param(
                ["inspect", "--extras", "more"],
                "only makes sense with --dependencies",
                id="inspect without dependencies",
            ),
            pytest.param(
                ["check", "--extras", "more"],
                "only makes sense with --max-total-size",
                id="check without a total",
            ),
            pytest.param(
                ["inspect", "--dependencies", "--extras", " more ,,other"],
                "no extra called 'other'",
                id="one unknown extra",
            ),
            pytest.param(
                ["inspect", "--dependencies", "--extras", "nope"],
                "no extra called 'nope'",
                id="only an unknown extra",
            ),
        ],
    )
    def test_refuses_extras_that_mean_nothing(
        self, app: Path, slimify: Slimify, command: list[str], message: str
    ) -> None:
        """A typo would otherwise look like a package without dependencies."""
        result = slimify(*command, app)
        assert result.code == 2
        assert message in result.err


class TestSlim:
    """`slimify slim` writes a smaller wheel, and never replaces one by accident."""

    @pytest.mark.usefixtures("wheel")
    @pytest.mark.parametrize(
        "options",
        [
            pytest.param([], id="none"),
            pytest.param(["-o", "out", "--dry-run"], id="two"),
        ],
    )
    def test_needs_one_destination(self, options: list[str]) -> None:
        """Nothing is replaced unless that was asked for."""
        with pytest.raises(SystemExit) as error:
            main(["slim", "dist/x.whl", *options])
        assert error.value.code == 2

    def test_replaces_a_wheel_only_with_in_place(
        self, wheel: Path, slimify: Slimify, subtests: pytest.Subtests
    ) -> None:
        """Writing to the directory of the wheel would replace it too."""
        before = wheel.read_bytes()
        with subtests.test("directory of the wheel"):
            result = slimify("slim", wheel, "-o", "dist/../dist")
            assert result.code == 2
            assert "use --in-place" in result.err
            assert wheel.read_bytes() == before, "the wheel was replaced"
        with subtests.test("--in-place"):
            assert slimify("slim", wheel, "--in-place").code == 0
            assert len(wheel.read_bytes()) < len(before)

    def test_json_is_complete(
        self, wheel: Path, slimify: Slimify, subtests: pytest.Subtests
    ) -> None:
        """A script can find the new wheel, and what is different."""
        result = slimify("slim", wheel, "-o", "out", "--comments", "all", "--json")
        assert result.code == 0
        [report] = json.loads(result.out)
        with subtests.test("the new wheel"):
            assert Path(report["output"]).stat().st_size == report["new_size"]
        with subtests.test("savings"):
            assert report["savings"] == report["size"] - report["new_size"] > 0
        with subtests.test("removed files"):
            assert len(report["removed"]) == 3
        with subtests.test("changed modules"):
            assert [file["path"] for file in report["changed"]] == [
                "greetings/cli.py",
                "greetings/core.py",
            ]

    def test_reports_what_needs_attention(
        self, tmp_path: Path, slimify: Slimify, subtests: pytest.Subtests
    ) -> None:
        """Slimify can't judge these, so a person has to."""
        extra = {
            "greetings/old.py": "print 'hello'",
            "greetings/odd.py": "print(len.__doc__)",
        }
        wheel = build_wheel(tmp_path, extra)
        result = slimify("slim", wheel, "--dry-run", "--docstrings", "all")
        assert result.code == 0
        with subtests.test("a module that was skipped"):
            message = "greetings/old.py: this Python version can't parse it"
            assert message in result.out
        with subtests.test("a module that reads docstrings"):
            message = "compare the wheels with verify:\n  greetings/odd.py"
            assert message in result.out


class TestCheck:
    """`slimify check` fails when a wheel is larger than its maintainers want."""

    def test_explains_what_takes_the_space(
        self, wheel: Path, slimify: Slimify, subtests: pytest.Subtests
    ) -> None:
        """That is only of interest when the wheel is too large."""
        command = ("check", wheel, "--keep", "greetings/tests")
        with subtests.test("small enough"):
            result = slimify(*command)
            assert result.code == 0
            assert "Made of" not in result.out
        with subtests.test("too large"):
            result = slimify(*command, "--max-size", "1kB")
            assert result.code == 1
            assert "over the limit of 1.0 kB\n\nMade of:\n" in result.out
            assert "Largest files:" in result.out


class TestCheckTotal:
    """The total with dependencies has a limit of its own."""

    LIMIT = ("--max-total-size", "5kB")

    @pytest.fixture
    def app(self, tmp_path: Path, index: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
        """Build a package with a large dependency, and a small one for an extra."""
        monkeypatch.chdir(tmp_path)
        build_package(index, "large", 9000)
        build_package(index, "small", 10)
        requires = ["large", "small; extra == 'more'"]
        return build_package(tmp_path, "app", 10, requires)

    def test_names_the_large_dependencies(self, app: Path, slimify: Slimify) -> None:
        """The maintainer sees which one to look at, and why it is there."""
        result = slimify("check", app, *self.LIMIT)
        assert result.code == 1
        assert "over the total limit of 5.0 kB" in result.out
        assert "large 1.0, needed by app" in result.out

    def test_can_leave_out_dependencies(
        self, app: Path, slimify: Slimify, subtests: pytest.Subtests
    ) -> None:
        """Some can't be avoided, so counting them doesn't help."""
        options = ("--exclude-dependencies", "large,typo", "--extras", "more")
        result = slimify("check", app, *self.LIMIT, *options)
        with subtests.test("the rest is small enough"):
            assert result.code == 0
            assert "with the dependencies that count): ok" in result.out
        with subtests.test("a name that doesn't occur is reported"):
            assert "Not among the dependencies here: typo" in result.out

    def test_can_count_only_some_dependencies(
        self, app: Path, slimify: Slimify, subtests: pytest.Subtests
    ) -> None:
        """What doesn't count is still shown, with its name."""
        settings = 'max-total-size = "1kB"\ninclude-dependencies = "small"\n'
        Path("slimify.toml").write_text(settings, encoding="utf-8")
        result = slimify("check", app, "--extras", "more")
        assert result.code == 1
        with subtests.test("total"):
            assert "Without the 1 that you don't count, it is" in result.out
        with subtests.test("dependency"):
            assert "large 1.0, needed by app (not counted)" in result.out

    def test_needs_a_limit(self, app: Path, slimify: Slimify) -> None:
        """Without one, nothing has to be looked up."""
        result = slimify("check", app)
        assert result.code == 0
        assert "with dependencies" not in result.out


class TestVerify:
    """`slimify verify` tells whether two wheels do the same."""

    def test_fails_for_a_difference(
        self, wheel: Path, slimify: Slimify, subtests: pytest.Subtests
    ) -> None:
        """The exit code can stop a release."""
        broken = {"greetings/cli.py": "import not_there"}
        other = build_wheel(Path("other"), broken)
        with subtests.test("same wheel"):
            assert slimify("verify", wheel, wheel).code == 0
        with subtests.test("broken wheel"):
            result = slimify("verify", wheel, other)
            assert result.code == 1
            assert "greetings.cli: ModuleNotFoundError" in result.out
            assert result.out.endswith("Compared 5 modules: 1 changed.\n")


class TestDiagnose:
    """`slimify diagnose` finds what a package breaks without."""

    @pytest.fixture
    def reader(self, tmp_path: Path) -> Path:
        """Build a wheel in which one module needs two docstrings of another."""
        many = "\n".join(f'def f{n}():\n    """Text {n}."""' for n in range(2))
        reader = "from greetings import many\n[f(many) for f in [lambda m: 0]]\n"
        reader += "for n in range(2): getattr(many, f'f{n}').__doc__[0]"
        files = {"greetings/many.py": many, "greetings/reader.py": reader}
        return build_wheel(tmp_path / "dist", files)

    def test_groups_what_is_needed_with_a_tip(
        self, reader: Path, slimify: Slimify, subtests: pytest.Subtests
    ) -> None:
        """One change in that place solves all of it."""
        result = slimify("diagnose", reader, "--docstrings", "all")
        assert result.code == 0
        with subtests.test("group"):
            assert result.out.count("needs 2 docstrings:") == 1
        with subtests.test("tip"):
            assert "Tip: allow for a missing docstring" in result.out

    def test_json_lists_each_need(self, reader: Path, slimify: Slimify) -> None:
        """A script gets them one by one, with the place that needs it."""
        result = slimify("diagnose", reader, "--docstrings", "all", "--json")
        assert result.code == 0
        needs = json.loads(result.out)["needs"]
        assert len(needs) == 2
        assert needs[0]["kind"] == "docstring"
        assert needs[0]["problem"]["path"] == "greetings/reader.py"

    def test_never_replaces_the_original(self, reader: Path, slimify: Slimify) -> None:
        """Diagnosing is for looking, so it has no --in-place."""
        before = reader.read_bytes()
        result = slimify("diagnose", reader, "-o", reader.parent)
        assert result.code == 2
        assert "would replace" in result.err
        assert reader.read_bytes() == before, "the wheel was replaced"

    def test_takes_one_wheel(self, reader: Path, slimify: Slimify) -> None:
        """The report is about a single package."""
        (reader.parent / "other.whl").write_bytes(reader.read_bytes())
        result = slimify("diagnose", reader.parent / "*.whl")
        assert result.code == 2
        assert "matches 2 files" in result.err

    def test_refuses_a_command_that_always_fails(
        self, reader: Path, slimify: Slimify
    ) -> None:
        """It can't tell a good wheel from a bad one."""
        result = slimify("diagnose", reader, "--command", "exit 3")
        assert result.code == 2
        assert "with the original wheel too" in result.err

    def test_says_when_nothing_is_needed(
        self, tmp_path: Path, slimify: Slimify, subtests: pytest.Subtests
    ) -> None:
        """Then everything can go, as far as slimify can see."""
        wheel = build_wheel(tmp_path, {"greetings/broken.py": "import not_installed"})
        result = slimify("diagnose", wheel, "--comments", "all")
        assert result.code == 0
        with subtests.test("conclusion"):
            assert "Nothing breaks." in result.out
        with subtests.test("what it couldn't see"):
            message = "can't be imported here:\n  greetings.broken"
            assert message in result.out


class TestBadge:
    """`slimify badge` shows how much smaller a wheel is."""

    @pytest.fixture
    def slimmed(self, wheel: Path, slimify: Slimify) -> Path:
        """Slim the wheel without its comments."""
        result = slimify("slim", wheel, "-o", "out", "--comments", "all")
        assert result.code == 0, result.err
        return Path("out") / wheel.name

    @pytest.mark.parametrize(
        "arguments",
        [
            pytest.param(
                [f"dist/{WHEEL_NAME}", "--comments", "all"], id="slims by itself"
            ),
            pytest.param(
                [f"dist/{WHEEL_NAME}", f"out/{WHEEL_NAME}"], id="compares two wheels"
            ),
        ],
    )
    def test_compares_with_the_original(
        self, wheel: Path, slimmed: Path, slimify: Slimify, arguments: list[str]
    ) -> None:
        """Both ways give the same badge."""
        result = slimify("badge", *arguments)
        assert result.code == 0
        sizes = wheel.stat().st_size, slimmed.stat().st_size
        assert result.out == f"{badge_markdown(*sizes)}\n"

    def test_can_write_a_file(
        self, wheel: Path, slimmed: Path, slimify: Slimify
    ) -> None:
        """A website can then serve it, so nothing is printed."""
        result = slimify(
            "badge", wheel, slimmed, "--format", "json", "-o", "badge.json"
        )
        assert (result.code, result.out) == (0, "")
        sizes = wheel.stat().st_size, slimmed.stat().st_size
        text = Path("badge.json").read_text(encoding="utf-8")
        assert text == f"{badge_json(*sizes)}\n"
