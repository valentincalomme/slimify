"""Tests for `slimify badge`."""

from pathlib import Path

import pytest

from slimify.badge import badge_json, badge_markdown
from tests.cli.conftest import Slimify
from tests.demo import WHEEL_NAME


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
