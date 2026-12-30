"""Rules for what slimify prints."""

import json

import pytest
from hypothesis import given
from hypothesis import strategies as st

from slimify._as_text import printable
from slimify.badge import badge_json
from slimify.settings import format_size, parse_size


class TestOutput:
    """What slimify prints can be trusted."""

    @given(st.integers(0, 10**11))
    def test_sizes_can_be_read_back(self, size: int) -> None:
        """What slimify prints can be used as a limit, and is close to the real size."""
        text = format_size(size)
        assert parse_size(text) == pytest.approx(size, rel=0.051)
        assert len(text) <= len("999.9 MB"), "the text is too long for a table"

    @given(st.integers(1, 10**9), st.integers(0, 10**9))
    def test_badge_never_promises_too_much(self, size: int, new_size: int) -> None:
        """The percentage is at most what was saved, and less than one percent off."""
        message = json.loads(badge_json(size, new_size))["message"]
        shown_size, savings = message.removesuffix(")").split(" (")
        assert shown_size == format_size(new_size), "the badge shows another size"
        if savings == "nothing to remove":
            assert new_size >= size, "the badge hides what was saved"
            return
        percent = 0 if savings.startswith("<1%") else int(savings.split("%")[0])
        assert percent <= 100 * (size - new_size) / size < percent + 1, (
            f"the badge says {message!r}"
        )

    @given(st.text())
    def test_printed_text_is_harmless(self, text: str) -> None:
        """A name from a wheel can't control a terminal, or start a new line."""
        printed = printable(text)
        assert printed.isascii(), (
            f"{printed!r} has letters that a terminal may not know"
        )
        assert printed.isprintable(), f"{printed!r} has control characters"
