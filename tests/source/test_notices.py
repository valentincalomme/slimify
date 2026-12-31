"""Tests for removing comments next to a licence notice, which itself has to stay."""

import pytest

from tests.source.helpers import slim, without_comments


class TestNotesInANotice:
    """A note between developers goes, and the text around it stays."""

    @pytest.mark.parametrize(
        ("before", "after"),
        [
            pytest.param(
                "# Copyright Ada\n# TODO: ask Bob\n# All rights reserved.\nx\n",
                "# Copyright Ada\n#\n# All rights reserved.\nx\n",
                id="in the middle",
            ),
            pytest.param(
                "# Copyright Ada\n# TODO: ask Bob\n#   and Eve\nx\n",
                "# Copyright Ada\n#\n#\nx\n",
                id="with a second line",
            ),
            pytest.param(
                "x\n# Copyright Ada\n# TODO: ask Bob\n# All rights reserved.\n",
                "x\n# Copyright Ada\n#\n# All rights reserved.\n",
                id="below other code",
            ),
            pytest.param(
                "# Copyright Ada\n# TODO: fix the licence\nx\n",
                "# Copyright Ada\n#\nx\n",
                id="about the licence",
            ),
            pytest.param(
                "# Copyright Ada  # noqa: E501\n# ruff: noqa\nx\n",
                "# Copyright Ada\n#\nx\n",
                id="for a tool",
            ),
        ],
    )
    def test_go_with_all_comments(self, before: str, after: str) -> None:
        """An empty comment takes their place, which keeps the notice in one piece."""
        assert without_comments(before) == after

    def test_each_kind_goes_by_itself(self) -> None:
        """People can remove a TODO, and leave what tools need."""
        source = "# Copyright Ada\n# TODO: ask Bob\n# ruff: noqa\nx\n"
        todos = "# Copyright Ada\n#\n# ruff: noqa\nx\n"
        directives = "# Copyright Ada\n# TODO: ask Bob\n#\nx\n"
        assert slim(source, comments=("todos",)) == todos
        assert slim(source, comments=("directives",)) == directives

    @pytest.mark.parametrize(
        "note",
        [
            pytest.param("# TODO: choose a licence", id="todo"),
            pytest.param("# pylint: disable=missing-license", id="directive"),
        ],
    )
    def test_do_not_make_a_notice(self, note: str) -> None:
        """Without a real notice, the comments around it are not protected."""
        assert without_comments(f"{note}\n# Acme pays late\nx\n") == "\n\nx\n"


class TestNoticesThatLookLikeNotes:
    """A notice that is gone by mistake is worse than a comment that is left."""

    @pytest.mark.parametrize(
        "source",
        [
            pytest.param("# Hack: Copyright 2018 Ada\nx\n", id="name like a TODO"),
            pytest.param("# Black: Copyright Ada\nx\n", id="name of a tool"),
            pytest.param("# XXX (c) 2018 Ada\nx\n", id="short sign"),
            pytest.param("# TODO SPDX-License-Identifier: MIT\nx\n", id="SPDX"),
        ],
    )
    def test_stay(self, source: str) -> None:
        """They name an owner, a year or a licence."""
        assert without_comments(source) == source

    @pytest.mark.parametrize(
        ("before", "after"),
        [
            pytest.param(
                "# TODO: replace\n#  Copyright Ada\n#  All rights reserved.\nx\n",
                "#\n#  Copyright Ada\n#  All rights reserved.\nx\n",
                id="notice below a TODO",
            ),
            pytest.param(
                "#  Copyright Ada\n#  TODO: year\n#  All rights reserved.\nx\n",
                "#  Copyright Ada\n#\n#  All rights reserved.\nx\n",
                id="same indentation",
            ),
        ],
    )
    def test_indented_notice_is_not_part_of_a_todo(
        self, before: str, after: str
    ) -> None:
        """Only lines that are indented further than the TODO belong to it."""
        assert without_comments(before) == after
