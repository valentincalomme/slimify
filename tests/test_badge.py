"""Tests for the badge."""

import json

import pytest

from slimify.badge import badge_json, badge_markdown


class TestBadgeMessage:
    """The badge tells visitors of a project how much smaller its wheel became."""

    @pytest.mark.parametrize(
        ("size", "new_size", "message"),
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
        self, size: int, new_size: int, message: str
    ) -> None:
        """The percentage is rounded down, and a wheel that didn't shrink has none."""
        assert json.loads(badge_json(size, new_size))["message"] == message


class TestBadgeFormats:
    """The badge is made for shields.io, as a file or as a link."""

    def test_json_has_the_keys_that_shields_reads(self) -> None:
        """An endpoint badge is not shown if one of these is missing."""
        assert json.loads(badge_json(1000, 770)) == {
            "schemaVersion": 1,
            "label": "slimify",
            "message": "23% smaller",
            "color": "brightgreen",
        }

    def test_markdown_escapes_the_percent_sign(self) -> None:
        """Otherwise the URL is broken."""
        assert badge_markdown(100, 77) == (
            "[![slimify: 23% smaller]"
            "(https://img.shields.io/badge/slimify-23%25%20smaller-brightgreen)]"
            "(https://github.com/valentincalomme/slimify)"
        )
