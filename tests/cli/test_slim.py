"""Tests for `slimify slim`."""

import json
from pathlib import Path

import pytest

from slimify.cli import main
from tests.cli.conftest import Slimify
from tests.demo import build_wheel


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
