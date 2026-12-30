"""Tests for `slimify verify`."""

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
