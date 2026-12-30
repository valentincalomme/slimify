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


def test_same_wheel(tmp_path: Path) -> None:
    """Modules in a data directory are found too, and tests that need pytest work."""
    wheel = build_wheel(
        tmp_path,
        {
            "greetings-1.0.data/purelib/extra.py": "import greetings",
            "greetings/__main__.py": "raise SystemExit",
            "greetings/not-a-module.py": "raise SystemExit",
        },
    )
    result = verify_wheel(wheel, wheel)
    assert result.differences == ()
    assert result.not_importable == ()
    assert result.compared == (
        "extra",
        "greetings",
        "greetings.cli",
        "greetings.core",
        "greetings.tests",
        "greetings.tests.test_core",
    )


def test_finds_differences(tmp_path: Path) -> None:
    """Errors, lost names and crashes are told apart, and later modules still run."""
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
    assert result.differences == (
        Difference("greetings.a", "ZeroDivisionError: division by zero"),
        Difference("greetings.b", "lost y"),
        Difference("greetings.c", "stopped the Python process"),
        Difference("greetings.d", "SystemExit: "),
    )
    assert "greetings.tests.test_core" in result.compared


def test_ignores_what_was_already_broken(tmp_path: Path) -> None:
    """A module that needs something else can't be compared."""
    wheel = build_wheel(tmp_path, {"greetings/a.py": "import not_installed"})
    result = verify_wheel(wheel, wheel)
    assert result.not_importable == ("greetings.a",)
    assert result.differences == ()


def test_module_that_never_finishes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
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


def test_python_that_does_not_start(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Without this check, it would try forever."""

    def fake(command: list[str], **_: object) -> subprocess.CompletedProcess[bytes]:
        return subprocess.CompletedProcess(command, 1)

    monkeypatch.setattr(verification.subprocess, "run", fake)
    wheel = build_wheel(tmp_path)
    with pytest.raises(OSError, match="could not be started"):
        verify_wheel(wheel, wheel)


def test_environment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The wheel comes first, and what the user has set still counts."""
    folders = [tmp_path / "x.data" / name for name in ("purelib", "platlib")]
    for folder in folders:
        folder.mkdir(parents=True)
    ours = [str(path) for path in (tmp_path, *folders)]
    monkeypatch.setenv("PYTHONPATH", "theirs")
    environment = environment_for(tmp_path)
    assert environment["PYTHONPATH"].split(os.pathsep) == [*ours, "theirs"]
    assert environment["PYTHONDONTWRITEBYTECODE"] == "1"
    assert environment.keys() >= os.environ.keys()
    monkeypatch.delenv("PYTHONPATH")
    assert environment_for(tmp_path)["PYTHONPATH"].split(os.pathsep) == ours


def test_modules_can_print(tmp_path: Path, capfd: pytest.CaptureFixture[str]) -> None:
    """Their output would end up in the middle of a report."""
    code = "import sys\nprint('out')\nprint('err', file=sys.stderr)"
    wheel = build_wheel(tmp_path, {"greetings/a.py": code})
    assert "greetings.a" in verify_wheel(wheel, wheel).compared
    assert capfd.readouterr() == ("", "")


def test_lists_lost_names() -> None:
    """All of them, in order."""
    old = Outcome(None, frozenset("cab"), None)
    assert compare_outcomes(old, Outcome(None, frozenset("a"), None)) == "lost b, c"
