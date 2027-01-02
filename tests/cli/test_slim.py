"""Tests for `slimify slim`."""

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from slimify.cli import main
from tests.cli.conftest import Slimify
from tests.demo import build_package, build_wheel, retag_wheel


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

    def test_explains_why_code_goes(
        self, wheel: Path, slimify: Slimify, subtests: pytest.Subtests
    ) -> None:
        """Without a setting, the name of the wheel is the reason."""
        source = "import sys\nif sys.platform == 'win32':\n    import winreg\n"
        built = build_wheel(wheel.parent, {"greetings/a.py": source})
        linux = retag_wheel(built, "py3-none-linux_x86_64")
        text = "Code for other systems goes, because the name of the wheel says"
        for option, explained in {"spaces": True, "none": False}.items():
            with subtests.test(option):
                result = slimify("slim", linux, "--dry-run", "--code", option)
                assert (text in result.out) is explained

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

    def test_adds_the_sizes_to_a_summary(self, wheel: Path, slimify: Slimify) -> None:
        """GitHub shows this file, which other steps write to as well."""
        summary = Path("summary.md")
        summary.write_text("# Release\n\n", encoding="utf-8")
        assert slimify("slim", wheel, "--dry-run", "--summary", summary).code == 0
        table = r"""# Release

\| Wheel \| Before \| After \| Difference \|
\| --- \| ---: \| ---: \| ---: \|
\| `greetings-1\.0-py3-none-any\.whl` \| 4\.\d kB \| 2\.\d kB \| 4\d\.\d% smaller \|

"""
        assert re.fullmatch(table, summary.read_text(encoding="utf-8"))


@pytest.mark.usefixtures("index")
class TestSlimVerify:
    """`slimify slim --verify` only writes a wheel that still works."""

    def test_writes_a_wheel_that_works(self, wheel: Path, slimify: Slimify) -> None:
        """The report says that both wheels were compared."""
        result = slimify("slim", wheel, "-o", "out", "--verify")
        assert result.code == 0
        assert "Compared 3 modules: no differences.\nWritten to" in result.out
        assert Path("out", wheel.name).exists(), "no wheel was written"

    def test_finds_the_dependencies(
        self, tmp_path: Path, index: Path, slimify: Slimify
    ) -> None:
        """Without them, the module could not be imported from either wheel."""
        build_package(index, "needed", 10)
        app = build_package(
            tmp_path, "app", 10, ["needed"], code="import needed  # noqa"
        )
        out = tmp_path / "out"
        result = slimify("slim", app, "-o", out, "--verify", "--comments", "all")
        assert result.code == 0, result.err
        assert "Compared 1 module: no differences." in result.out

    def test_leaves_a_wheel_alone_that_would_break(
        self, tmp_path: Path, slimify: Slimify, subtests: pytest.Subtests
    ) -> None:
        """Replacing the original would lose the only one that works."""
        code = "def f():\n    'Help.'\n\n\nHELP = f.__doc__.upper()\n"
        wheel = build_wheel(tmp_path, {"greetings/shell.py": code})
        before = wheel.read_bytes()
        command = ("slim", wheel, "--in-place", "--verify", "--docstrings", "all")
        with subtests.test("report"):
            result = slimify(*command)
            assert result.code == 1
            assert "greetings.shell: AttributeError" in result.out
            assert "Nothing was written" in result.out
        with subtests.test("JSON"):
            result = slimify(*command, "--json")
            [report] = json.loads(result.out)
            assert result.code == 1
            assert report["output"] is None
            [difference] = report["verification"]["differences"]
            assert difference["module"] == "greetings.shell"
        with subtests.test("the original"):
            assert wheel.read_bytes() == before, "the wheel was replaced"
        with subtests.test("summary"):
            assert slimify(*command, "--summary", tmp_path / "summary.md").code == 1
            assert not (tmp_path / "summary.md").exists()

    def test_does_not_trust_what_it_could_not_compare(
        self, tmp_path: Path, slimify: Slimify
    ) -> None:
        """No differences would sound as if the wheel works."""
        app = build_package(tmp_path, "app", 10, code="import not_there")
        result = slimify("slim", app, "-o", tmp_path / "out", "--verify")
        assert result.code == 2
        assert "nothing could be compared, so it was not written" in result.err
        assert not (tmp_path / "out").exists()

    def test_runs_a_command_before_it_writes(
        self, tmp_path: Path, slimify: Slimify, subtests: pytest.Subtests
    ) -> None:
        """Here the docstring is only read when the function is called."""
        code = "def f():\n    'Help.'\n    return f.__doc__.upper()\n"
        wheel = build_wheel(tmp_path, {"greetings/shell.py": code})
        python = subprocess.list2cmdline([sys.executable, "-P"])
        test = f'{python} -c "import greetings.shell as s; s.f()"'
        command = ("slim", wheel, "-o", tmp_path / "out", "--verify", "--command")
        with subtests.test("a command that says nothing"):
            result = slimify(*command, "exit 0")
            assert result.code == 2
            assert "doesn't use the wheel" in result.err
            assert not (tmp_path / "out").exists()
        with subtests.test("the function breaks"):
            result = slimify(*command, test, "--docstrings", "all")
            assert result.code == 1
            assert "slimmed wheel: AttributeError" in result.out
            assert not (tmp_path / "out").exists()
        with subtests.test("the function works"):
            result = slimify(*command, test)
            assert result.code == 0
            assert (tmp_path / "out" / wheel.name).exists(), "no wheel was written"

    def test_refuses_a_command_without_verify(
        self, wheel: Path, slimify: Slimify
    ) -> None:
        """The command would not run, and nobody would notice."""
        result = slimify("slim", wheel, "-o", "out", "--command", "pytest")
        assert result.code == 2
        assert "--command only makes sense with --verify" in result.err
