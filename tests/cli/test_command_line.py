"""Tests for what all commands have in common."""

import contextlib
import runpy
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from slimify import __version__
from slimify.cli import main
from tests.cli.conftest import Slimify
from tests.demo import WHEEL_NAME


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

    @pytest.mark.parametrize(
        "command",
        [
            ["compare", "dist/*.whl", "dist/*.whl"],
            ["verify", "dist/*.whl", "dist/*.whl"],
            ["diagnose", "dist/*.whl"],
            ["badge", "dist/*.whl"],
            ["badge", "dist/*.whl", "dist/*.whl"],
        ],
        ids=" ".join,
    )
    def test_fills_in_a_pattern_for_one_wheel(
        self, command: list[str], wheel: Path, slimify: Slimify
    ) -> None:
        """The shells on Windows leave that to the program."""
        assert slimify(*command).code == 0
        shutil.copy(wheel, wheel.with_name("other-1.0-py3-none-any.whl"))
        result = slimify(*command)
        assert result.code == 2
        assert "matches 2 files, choose one wheel" in result.err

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
