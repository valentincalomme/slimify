"""Slimming and `slimify check` agree about comments, whatever the module looks like."""

from pathlib import PurePosixPath

from hypothesis import example, given
from hypothesis import strategies as st

from slimify._source import find_comments, slim_source
from slimify.settings import Code, Comments, Settings

NOTES = st.sampled_from(
    [
        "#",
        "# note",
        "# note  # noqa",
        "# noqa # type: ignore  # why",
        "# type: int",
        "# TODO: more",
        "#   of the same",
        "#   about the licence",
        "# TODO: fix the licence",
        "# TODO: Copyright 2026 Ada",
        "# pylint: disable=missing-license",
        "# Copyright Ada",
        "# Copyright Ada  # noqa",
        "# All rights reserved.",
        "# slimify: keep",
        "# TODO # slimify: keep",
        "# coding: utf-8",
        "#!/usr/bin/env python",
    ]
)
STATEMENTS = st.sampled_from(["", "x = 1", "def f():\n    # note\n    assert x"])
SOURCES = st.lists(
    NOTES | STATEMENTS | st.builds("{}  {}".format, STATEMENTS, NOTES), max_size=8
).map("\n".join)
KINDS = st.lists(
    st.sampled_from([*Comments, "# note", "# TODO*", "# Copyright*", "#*"]),
    min_size=1,
    unique=True,
).map(tuple)
PATHS = st.sampled_from(["demo/core.py", "demo/core.pyi"]).map(PurePosixPath)


class TestSlimmingAndChecking:
    """What `comments` removes is what `forbid-comments` refuses."""

    @given(SOURCES, KINDS, PATHS, st.sets(st.sampled_from(Code)))
    @example(
        "# Copyright Ada\n# TODO: fix the licence\nx = 1",
        ("all",),
        PurePosixPath("demo/core.py"),
        set(),
    )
    def test_nothing_is_refused_after_slimming(
        self, source: str, kinds: tuple[str, ...], path: PurePosixPath, code: set[Code]
    ) -> None:
        """Otherwise people would have to change their source by hand."""
        settings = Settings(comments=kinds, code=tuple(code))
        result = slim_source(source.encode(), settings, path)
        assert find_comments(result, kinds, path) == {}, "slimming left some behind"
        assert slim_source(result, settings, path) == result, "a second run changes it"

    @given(SOURCES, KINDS, PATHS)
    def test_nothing_changes_without_a_refused_comment(
        self, source: str, kinds: tuple[str, ...], path: PurePosixPath
    ) -> None:
        """A module that passes the check has nothing left to remove."""
        result = slim_source(source.encode(), Settings(comments=kinds), path)
        changed = result != source.encode()
        assert changed == bool(find_comments(source.encode(), kinds, path)), (
            "the check and slimming see other comments"
        )
