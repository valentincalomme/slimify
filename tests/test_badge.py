"""Tests for the badge."""

import json

import pytest

from slimify.badge import badge_json, badge_markdown


class TestBadgeMessage:
    """The badge tells how large a wheel is, and how much smaller it became."""

    @pytest.mark.parametrize(
        ("size", "new_size", "savings"),
        [
            pytest.param(1000, 770, "23% smaller", id="whole percentage"),
            pytest.param(1000, 761, "23% smaller", id="23.9% is rounded down"),
            pytest.param(1000, 990, "1% smaller", id="exactly 1%"),
            pytest.param(1000, 999, "<1% smaller", id="less than 1%"),
            pytest.param(1000, 1000, "nothing to remove", id="same size"),
            pytest.param(1000, 1100, "nothing to remove", id="larger"),
        ],
    )
    def test_never_promises_too_much(
        self, size: int, new_size: int, savings: str
    ) -> None:
        """The percentage is rounded down, and a wheel that didn't shrink has none."""
        message = json.loads(badge_json(size, new_size))["message"]
        assert message.endswith(f" ({savings})")

    def test_starts_with_the_size_after_slimming(self) -> None:
        """That is what people download, so not the size of the original."""
        message = json.loads(badge_json(100_000, 77_000))["message"]
        assert message == "77.0 kB (23% smaller)"


class TestBadgeFormats:
    """The badge is made for shields.io, as a file or as a link."""

    def test_json_has_the_keys_that_shields_reads(self) -> None:
        """An endpoint badge is not shown if one of these is missing."""
        assert json.loads(badge_json(1000, 770)) == {
            "schemaVersion": 1,
            "label": "slimify",
            "message": "770 B (23% smaller)",
            "color": "brightgreen",
        }

    def test_markdown_escapes_what_a_url_cannot_hold(self) -> None:
        """Otherwise the URL is broken."""
        assert badge_markdown(100, 77) == (
            "[![slimify: 77 B (23% smaller)]"
            "(https://img.shields.io/badge/slimify-77%20B%20%2823%25%20smaller%29-brightgreen)]"
            "(https://github.com/valentincalomme/slimify)"
        )
