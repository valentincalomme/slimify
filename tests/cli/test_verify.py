"""Tests for `slimify verify`."""

import subprocess
import sys
from pathlib import Path

import pytest

from tests.cli.conftest import Slimify
from tests.demo import build_wheel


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

    def test_runs_a_command_with_both_wheels(
        self, wheel: Path, slimify: Slimify, subtests: pytest.Subtests
    ) -> None:
        """A function that fails when it is called passes every import."""
        code = "def greet(name):\n    raise ValueError(name)\n\n\ndef shout(): pass"
        other = build_wheel(Path("other"), {"greetings/core.py": code})
        python = subprocess.list2cmdline([sys.executable, "-P"])
        command = f"{python} -c \"import greetings.core as c; c.greet('you')\""
        with subtests.test("same wheel"):
            result = slimify("verify", wheel, wheel, "--command", command)
            assert result.code == 0
            assert result.out.endswith("The command succeeds with both wheels.\n")
        with subtests.test("broken wheel"):
            result = slimify("verify", wheel, other, "--command", command)
            assert result.code == 1
            problem = "The command fails with the slimmed wheel: ValueError: you\n"
            assert result.out.endswith(problem)
        with subtests.test("command that says nothing"):
            result = slimify("verify", wheel, wheel, "--command", "exit 3")
            assert result.code == 2
            assert "already fails with the original wheel: exit code 3" in result.err
