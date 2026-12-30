"""Tests for comparing two wheels."""

import json
import os
import subprocess
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest

from slimify import verification
from slimify.verification import (
    Difference,
    Outcome,
    compare_outcomes,
    environment_for,
    verify_wheel,
)
from tests.demo import build_wheel

if TYPE_CHECKING:
    from collections.abc import Callable


class TestComparingWheels:
    """The same modules have to work before and after slimming."""

    def test_wheel_is_the_same_as_itself(
        self, tmp_path: Path, subtests: pytest.Subtests
    ) -> None:
        """Modules in a data directory count too, and so do tests that need pytest."""
        wheel = build_wheel(
            tmp_path,
            {
                "greetings-1.0.data/purelib/extra.py": "import greetings",
                "greetings/__main__.py": "raise SystemExit",
                "greetings/not-a-module.py": "raise SystemExit",
            },
        )
        result = verify_wheel(wheel, wheel)
        with subtests.test("nothing is different"):
            assert result.differences == ()
            assert result.not_importable == ()
        with subtests.test("every module is compared, except for commands"):
            assert result.compared == (
                "extra",
                "greetings",
                "greetings.cli",
                "greetings.core",
                "greetings.tests",
                "greetings.tests.test_core",
            )

    def test_tells_apart_what_went_wrong(
        self, tmp_path: Path, subtests: pytest.Subtests
    ) -> None:
        """An error, a lost name and a crash each need another solution."""
        good = {f"greetings/{name}.py": "x = 1\ny = 2" for name in "abcd"}
        bad = {
            "greetings/a.py": "x = 1 / 0",
            "greetings/b.py": "x = 1",
            "greetings/c.py": "import os\nos._exit(3)",
            "greetings/d.py": "raise SystemExit",
        }
        result = verify_wheel(
            build_wheel(tmp_path / "old", good), build_wheel(tmp_path / "new", bad)
        )
        with subtests.test("each problem is described"):
            assert result.differences == (
                Difference("greetings.a", "ZeroDivisionError: division by zero"),
                Difference("greetings.b", "lost y"),
                Difference("greetings.c", "stopped the Python process"),
                Difference("greetings.d", "SystemExit: "),
            )
        with subtests.test("later modules still run"):
            assert "greetings.tests.test_core" in result.compared

    def test_lists_every_lost_name(self) -> None:
        """They are in alphabetical order, so the report is always the same."""
        old = Outcome(None, frozenset("cab"), None)
        assert compare_outcomes(old, Outcome(None, frozenset("a"), None)) == "lost b, c"

    def test_ignores_what_was_already_broken(self, tmp_path: Path) -> None:
        """A module that needs something else can't be compared."""
        wheel = build_wheel(tmp_path, {"greetings/a.py": "import not_installed"})
        result = verify_wheel(wheel, wheel)
        assert result.not_importable == ("greetings.a",)
        assert result.differences == (), "slimming didn't break it"


class TestRunningModules:
    """Modules run in a process of their own, whatever they do there."""

    def test_finds_the_wheel_before_other_packages(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, subtests: pytest.Subtests
    ) -> None:
        """The wheel comes first, and what the user has set still counts."""
        folders = [tmp_path / "x.data" / name for name in ("purelib", "platlib")]
        for folder in folders:
            folder.mkdir(parents=True)
        ours = [str(path) for path in (tmp_path, *folders)]
        monkeypatch.setenv("PYTHONPATH", "theirs")
        environment = environment_for(tmp_path)
        with subtests.test("before the packages of the user"):
            assert environment["PYTHONPATH"].split(os.pathsep) == [*ours, "theirs"]
        with subtests.test("other variables stay"):
            assert environment.keys() >= os.environ.keys()
        with subtests.test("no bytecode is written"):
            assert environment["PYTHONDONTWRITEBYTECODE"] == "1"
        with subtests.test("dependencies come between them"):
            needed = environment_for(tmp_path, tmp_path / "needed")["PYTHONPATH"]
            places = [*ours, str(tmp_path / "needed"), "theirs"]
            assert needed.split(os.pathsep) == places
        monkeypatch.delenv("PYTHONPATH")
        with subtests.test("without packages of the user"):
            environment = environment_for(tmp_path)
            assert environment["PYTHONPATH"].split(os.pathsep) == ours

    def test_hides_what_modules_print(
        self, tmp_path: Path, capfd: pytest.CaptureFixture[str]
    ) -> None:
        """Their output would end up in the middle of a report."""
        code = "import sys\nprint('out')\nprint('err', file=sys.stderr)"
        wheel = build_wheel(tmp_path, {"greetings/a.py": code})
        assert "greetings.a" in verify_wheel(wheel, wheel).compared
        assert capfd.readouterr() == ("", ""), "the output of the module was shown"

    def test_goes_on_after_a_module_that_never_finishes(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """It is reported like a crash, and the modules after it still run."""
        real = subprocess.run

        def fake(command: list[str], **options: object) -> object:
            assert options["timeout"] == 300
            names = json.loads(cast("bytes", options["input"]))
            if names[0] == "a_slow":
                Path(command[-2]).write_text(
                    '["a_slow", "started", null, null]\n', encoding="utf-8"
                )
                raise subprocess.TimeoutExpired(command, 300)
            return cast("Callable[..., object]", real)(command, **options)

        monkeypatch.setattr(verification.subprocess, "run", fake)
        wheel = build_wheel(tmp_path, {"a_slow.py": "", "zebra.py": ""})
        result = verify_wheel(wheel, wheel)
        assert result.not_importable == ("a_slow",)
        assert "zebra" in result.compared

    def test_gives_up_if_python_does_not_start(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Without this check, it would try forever."""

        def fake(command: list[str], **_: object) -> subprocess.CompletedProcess[bytes]:
            return subprocess.CompletedProcess(command, 1)

        monkeypatch.setattr(verification.subprocess, "run", fake)
        wheel = build_wheel(tmp_path)
        with pytest.raises(OSError, match="could not be started"):
            verify_wheel(wheel, wheel)
