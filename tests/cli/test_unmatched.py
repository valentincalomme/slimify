"""Tests for the warning about patterns that match no file."""

import json
from pathlib import Path

import pytest

from tests.cli.conftest import Slimify
from tests.demo import build_package

SETTINGS = """
keep = ["greetings/tset/*", "greetings/tests/names.csv"]
remove = ["nothing/*", "greetings/words.json"]

[[overrides]]
files = ["greetings/cor.py", "greetings/cli.py"]
comments = "none"

[[overrides]]
files = "greetings/cor.py"
docstrings = "none"
"""
KEEP = "keep: 'greetings/tset/*'"
REMOVE = "remove: 'nothing/*'"
OVERRIDES = "overrides: 'greetings/cor.py'"


def warnings(*patterns: str, origin: str = "slimify.toml") -> str:
    """Return what is printed about these patterns."""
    return "".join(
        f"slimify: warning: {pattern} matches no file in the package (from {origin})\n"
        for pattern in patterns
    )


class TestUnmatchedPatterns:
    """A typing mistake in a pattern would otherwise go unnoticed."""

    @pytest.mark.parametrize(
        ("command", "expected"),
        [
            pytest.param(["slim", "--dry-run"], [KEEP, REMOVE, OVERRIDES], id="slim"),
            pytest.param(["inspect"], [KEEP, REMOVE, OVERRIDES], id="inspect"),
            # Once a wheel is slimmed, a pattern in `remove` has nothing left to match.
            pytest.param(["check"], [KEEP, OVERRIDES], id="check"),
            pytest.param(["check", "--slim"], [KEEP, REMOVE, OVERRIDES], id="--slim"),
        ],
    )
    def test_are_named_once_with_their_place(
        self, wheel: Path, slimify: Slimify, command: list[str], expected: list[str]
    ) -> None:
        """Those that do match something are not mentioned."""
        Path("slimify.toml").write_text(SETTINGS, encoding="utf-8")
        assert slimify(*command, wheel).err == warnings(*expected)

    def test_are_no_error(self, wheel: Path, slimify: Slimify) -> None:
        """A pattern can be right for another wheel, so the command still succeeds."""
        result = slimify("slim", wheel, "--dry-run", "--keep", "typo")
        assert result.code == 0
        assert result.err == warnings("keep: 'typo'", origin="--keep")

    def test_are_in_the_json_of_each_wheel(
        self, wheel: Path, slimify: Slimify, subtests: pytest.Subtests
    ) -> None:
        """The warning goes to stderr, so the report stays valid JSON."""
        for command in (["slim", "--dry-run"], ["inspect"]):
            with subtests.test(command[0]):
                result = slimify(*command, wheel, "--keep", "typo", "--json")
                [report] = json.loads(result.out)
                assert report["unmatched"] == [{"setting": "keep", "pattern": "typo"}]


class TestSeveralWheels:
    """The same settings are for all wheels, and those can hold different files."""

    @pytest.mark.parametrize("command", [["slim", "--dry-run"], ["inspect"], ["check"]])
    def test_a_match_in_one_of_them_is_enough(
        self, wheel: Path, slimify: Slimify, command: list[str]
    ) -> None:
        """Only a pattern that matches in none of them looks like a mistake."""
        other = build_package(Path("dist"), "other", 10)
        patterns = ("--keep", "greetings/tests", "--keep", "other.py", "--keep", "typo")
        result = slimify(*command, wheel, other, *patterns)
        assert result.err == warnings("keep: 'typo'", origin="--keep")

    @pytest.mark.parametrize("command", [["slim", "--dry-run"], ["inspect"], ["check"]])
    def test_one_that_cannot_be_read_may_have_the_file(
        self, wheel: Path, slimify: Slimify, command: list[str]
    ) -> None:
        """Nobody knows whether the pattern is wrong, so only the error is shown."""
        result = slimify(*command, wheel, "missing.whl", "--keep", "typo")
        assert result.code == 2
        assert "missing.whl" in result.err
        assert "warning" not in result.err

    def test_a_failed_check_still_warns(self, wheel: Path, slimify: Slimify) -> None:
        """A wrong pattern in `keep` can be the reason that it fails."""
        result = slimify("check", wheel, "--keep", "greetings/tset")
        assert result.code == 1
        assert result.err == warnings("keep: 'greetings/tset'", origin="--keep")
