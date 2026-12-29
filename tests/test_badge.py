"""Tests for the badge."""

import json

import pytest

from slimify.badge import badge_json, badge_markdown


@pytest.mark.parametrize(
    ("size", "new_size", "message"),
    [
        (1000, 770, "23% smaller"),
        (1000, 761, "23% smaller"),
        (1000, 990, "1% smaller"),
        (1000, 999, "<1% smaller"),
        (1000, 1000, "nothing to remove"),
        (1000, 1100, "nothing to remove"),
    ],
)
def test_message(size: int, new_size: int, message: str) -> None:
    """The percentage is rounded down, so that it never promises too much."""
    assert json.loads(badge_json(size, new_size)) == {
        "schemaVersion": 1,
        "label": "slimify",
        "message": message,
        "color": "brightgreen",
    }


def test_markdown_escapes_the_percent_sign() -> None:
    """Otherwise the URL is broken."""
    assert badge_markdown(100, 77) == (
        "[![slimify: 23% smaller]"
        "(https://img.shields.io/badge/slimify-23%25%20smaller-brightgreen)]"
        "(https://github.com/valentincalomme/slimify)"
    )
