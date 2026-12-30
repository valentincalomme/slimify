"""Tests for removing comments from code."""

import pytest

from tests.source.helpers import slim, without_comments


class TestRemovingEveryComment:
    """With `comments = "all"`, only what a file can't do without stays."""

    @pytest.mark.parametrize(
        ("before", "after"),
        [
            pytest.param("# note\nx = 1\n", "\nx = 1\n", id="own line"),
            pytest.param("x = 1  # note\n", "x = 1\n", id="end of line"),
            pytest.param("x = 1  # note", "x = 1", id="no newline at the end"),
            pytest.param(
                "if x:\n    # note\n    y\n", "if x:\n\n    y\n", id="indented"
            ),
            pytest.param("if x:\n# note\n    y\n", "if x:\n\n    y\n", id="outdented"),
            pytest.param(
                "x = [\n    1,  # one\n]\n", "x = [\n    1,\n]\n", id="in a list"
            ),
            pytest.param("import os  # noqa: F401\n", "import os\n", id="noqa"),
            pytest.param("x = f()  # type: ignore\n", "x = f()\n", id="type: ignore"),
            pytest.param("x = 1  # pragma: no cover\n", "x = 1\n", id="pragma"),
            pytest.param("# %%\nx\n", "\nx\n", id="cell marker"),
            pytest.param("# only\n", "\n", id="nothing but a comment"),
            pytest.param("x = 'é'  # note\n", "x = 'é'\n", id="after wide characters"),
            pytest.param("x  # a # b\n", "x\n", id="hash in a comment"),
            pytest.param("x = 1\n\n\n# end\n", "x = 1\n\n\n\n", id="end of file"),
        ],
    )
    def test_removes_only_the_comment(self, before: str, after: str) -> None:
        """The comment is gone, and nothing else is."""
        assert without_comments(before) == after

    @pytest.mark.parametrize(
        "source",
        [
            pytest.param("x = '# not a comment'\n", id="string"),
            pytest.param('x = """\n# not a comment\n"""\n', id="multiline string"),
            pytest.param("x = f'{y} # {z}'\n", id="f-string"),
            pytest.param("x = '''a\\\n# b'''\n", id="escaped newline"),
            pytest.param("#!/usr/bin/env python\nx\n", id="shebang"),
            pytest.param("# -*- coding: utf-8 -*-\nx\n", id="encoding"),
            pytest.param(
                "#!/bin/python\n# coding: utf-8\nx\n", id="encoding on line 2"
            ),
            pytest.param("# Copyright 2026 Ada\n\n# All rights.\nx\n", id="copyright"),
            pytest.param("# SPDX-License-Identifier: MIT\nx\n", id="SPDX"),
            pytest.param(
                "x\n\n# Taken from y,\n# BSD licence.\nz\n", id="vendored code"
            ),
            pytest.param("# slimify: skip-file\nx  # note\n", id="skipped file"),
            pytest.param("x  # slimify: keep\n", id="kept line"),
            pytest.param("x  # noqa  # slimify: keep\n", id="kept behind noqa"),
            pytest.param("# slimify: keep-comments\nx  # note\n", id="kept comments"),
            pytest.param("", id="empty file"),
        ],
    )
    def test_keeps_what_is_not_a_comment_or_has_to_stay(self, source: str) -> None:
        """What is not a comment stays, and so does what a file can't do without."""
        assert without_comments(source) == source

    def test_licence_does_not_protect_other_comments(self) -> None:
        """Only the notice stays."""
        source = "# Copyright Ada\nx\n# note\ny\n"
        assert without_comments(source) == "# Copyright Ada\nx\n\ny\n"


MIXED = """\
import os  # noqa: F401
x = f()  # type: ignore[call-arg]  # it is untyped
y = 1  # the first  # pylint: disable=invalid-name
# fmt: off
# A normal comment that mentions noqa and TODO.
# TODO: make it faster
#   with a cache
# Another comment.
z = 2  # FIXME
# region Tools
"""


class TestChoosingComments:
    """Users can pick the kinds of comments that have to go."""

    @pytest.mark.parametrize(
        ("comments", "gone"),
        [
            pytest.param((), [], id="none"),
            pytest.param(
                ("directives",),
                [
                    "  # noqa: F401",
                    "  # type: ignore[call-arg]  # it is untyped",
                    "  # pylint: disable=invalid-name",
                    "# fmt: off",
                ],
                id="directives",
            ),
            pytest.param(
                ("todos",),
                ["# TODO: make it faster", "#   with a cache", "  # FIXME"],
                id="todos",
            ),
            pytest.param(("# region*",), ["# region Tools"], id="a pattern"),
            pytest.param(
                ("# region*", "# A*"),
                [
                    "# region Tools",
                    "# A normal comment that mentions noqa and TODO.",
                    "# Another comment.",
                ],
                id="two patterns",
            ),
        ],
    )
    def test_removes_only_the_chosen_kinds(
        self, comments: tuple[str, ...], gone: list[str]
    ) -> None:
        """Every other comment stays, and so does all code."""
        expected = MIXED
        for text in gone:
            assert expected.count(text) == 1, f"the example needs one {text!r}"
            expected = expected.replace(text, "")
        assert slim(MIXED, comments=comments) == expected

    def test_kinds_add_up(self) -> None:
        """Choosing two kinds is the same as removing one after the other."""
        both = slim(MIXED, comments=("directives", "todos"))
        one = slim(MIXED, comments=("directives",))
        assert both == slim(one, comments=("todos",))

    def test_licence_stays_even_if_chosen(self) -> None:
        """Many licences ask to keep the notice, so no setting can remove it."""
        licence = "# Copyright Ada\nx\n"
        assert slim(licence, comments=("# Copyright*",)) == licence

    @pytest.mark.parametrize(
        "comment",
        [
            "# noqa",
            "#noqa:E501",
            "# ruff: noqa",
            "# type:ignore",
            "# pyright: ignore[reportAny]",
            "# mypy: ignore-errors",
            "# pragma: no cover",
            "# fmt: skip",
            "# isort: split",
            "# nosec B101",
            "# noinspection PyBroadException",
            "# yapf: disable",
        ],
    )
    def test_knows_directives(self, comment: str) -> None:
        """These are for tools, not for people."""
        assert slim(f"x  {comment}\n", comments=("directives",)) == "x\n"

    @pytest.mark.parametrize(
        "comment",
        [
            "# types: ignored",
            "# black magic",
            "# x: int",
            "# todos are fun",
            "#: The size.",
        ],
    )
    def test_is_not_fooled_by_prose(self, comment: str) -> None:
        """A word that looks like a directive or a TODO is not one."""
        source = f"x  {comment}\n"
        assert slim(source, comments=("directives", "todos")) == source

    @pytest.mark.parametrize(
        ("before", "after"),
        [
            pytest.param(
                "# TODO: a\n#   b\n#   c\n#d\n# region  \n",
                "\n\n\n#d\n# region  \n",
                id="until a line that is not indented",
            ),
            pytest.param(
                "# TODO: a\nx  #   b\n", "\nx  #   b\n", id="not behind other code"
            ),
            pytest.param("#   a\n", "#   a\n", id="only after a TODO"),
        ],
    )
    def test_todo_goes_on_over_indented_lines(self, before: str, after: str) -> None:
        """The indented lines below a TODO are a part of it."""
        assert slim(before, comments=("todos",)) == after

    def test_pattern_ignores_spaces_at_the_end(self) -> None:
        """Nobody can see them, so they are no reason to keep a comment."""
        assert slim("x  # a  \n", comments=("# a",)) == "x\n"
