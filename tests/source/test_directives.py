"""Tests for the comments that tell slimify what to keep."""

from pathlib import PurePosixPath

import pytest

from slimify._source import find_docstrings
from slimify.settings import Settings
from tests.source.helpers import slim, without_comments


class TestDirectives:
    """Comments for slimify say what has to stay, for an item or a whole module."""

    SOURCE = '"""Doc."""\n\n# note\nx = 1\n\n\ndef f():{}\n    """Doc."""\n    x  # y\n'

    def test_keep_comments_only_keeps_comments(self) -> None:
        """The docstrings still go, also when it is on the line of an item."""
        source = self.SOURCE.format("  # slimify: keep-comments")
        result = slim(source, comments=("all",), docstrings=("all",))
        assert result == source.replace('    """Doc."""', "").replace('"""Doc."""', "")

    def test_keep_docstrings_only_keeps_docstrings(self) -> None:
        """The comments still go, except for the one for slimify."""
        source = self.SOURCE.format("  # slimify: keep-docstrings")
        result = slim(source, comments=("all",), docstrings=("all",))
        assert result == source.replace("# note", "").replace("  # y", "")
        found = find_docstrings(
            source.encode(), Settings(docstrings=("all",)), PurePosixPath("a.py")
        )
        assert found == {}, "diagnose would look for docstrings that stay anyway"

    def test_keep_code_only_keeps_code(self) -> None:
        """Comments and docstrings still go."""
        source = "def f(x):  # slimify: keep-code\n    assert x  # note\n"
        result = slim(source, comments=("all",), code=("asserts", "spaces"))
        assert result == source.replace("  # note", "")

    @pytest.mark.parametrize(
        "comment",
        [
            pytest.param("# slimify: keep-commentz", id="typing-mistake"),
            pytest.param("# put `# slimify: skip-file` on top", id="quoted"),
        ],
    )
    def test_ignores_what_only_looks_like_one(self, comment: str) -> None:
        """It goes like any other comment, and protects nothing."""
        assert without_comments(f"{comment}\nx  # note\n") == "\nx\n"

    @pytest.mark.parametrize(
        "directive",
        ["keep", "keep-code", "keep-comments", "keep-docstrings", "skip-file"],
    )
    @pytest.mark.parametrize("before", ["", "  # noqa"])
    def test_slimming_twice_is_the_same_as_once(
        self, directive: str, before: str
    ) -> None:
        """The comment stays, so the next run knows what to keep too."""
        comment = f"{before}  # slimify: {directive}"
        source = self.SOURCE.format(comment)
        once = slim(source, comments=("all",), docstrings=("all",))
        assert comment in once, "slimify removed its own comment"
        assert slim(once, comments=("all",), docstrings=("all",)) == once
