"""Tests for removing comments from type stubs, which are the `.pyi` files."""

import pytest

from slimify.settings import Code
from tests.source.helpers import slim

STUB = "demo/core.pyi"


class TestCommentsInStubs:
    """People can read a stub too, so notes go. Type checkers keep what they need."""

    @pytest.mark.parametrize(
        ("before", "after"),
        [
            pytest.param("# TODO: ask Bob\nx: int\n", "\nx: int\n", id="own line"),
            pytest.param("x: int  # note\n", "x: int\n", id="end of line"),
            pytest.param("x: int  # noqa\n", "x: int\n", id="for a linter"),
            pytest.param(
                "x: A  # ask Bob  # type: ignore[name]  # noqa  # or Eve\n",
                "x: A  # type: ignore[name]\n",
                id="around a comment for type checkers",
            ),
            pytest.param(
                "# Copyright Ada\n# TODO: ask Bob\nx: int\n",
                "# Copyright Ada\n#\nx: int\n",
                id="in a notice",
            ),
        ],
    )
    def test_go_with_all_comments(self, before: str, after: str) -> None:
        """The rest of the line stays."""
        assert slim(before, comments=("all",), path=STUB) == after

    @pytest.mark.parametrize("kind", ["all", "directives", "# *"])
    @pytest.mark.parametrize(
        "comment",
        [
            "# type: ignore[misc]",
            "# type: int",
            "# pyright: basic",
            "# mypy: implicit-optional",
            "# ty: ignore",
            "# pyre-strict",
        ],
    )
    def test_for_type_checkers_stay(self, comment: str, kind: str) -> None:
        """They can change what the stub means to the users of a package."""
        source = f"x = ...  {comment}\n"
        assert slim(source, comments=(kind,), path=STUB) == source

    def test_directives_leave_explanations(self) -> None:
        """Only what is for other tools goes, not the reason next to it."""
        source = "x: A  # type: ignore  # untyped\ny: B  # why  # noqa\n"
        expected = "x: A  # type: ignore  # untyped\ny: B  # why\n"
        assert slim(source, comments=("directives",), path=STUB) == expected


def test_only_comments_go() -> None:
    """Editors show the docstrings in a stub, and type hints are all it is for."""
    source = 'def f(x: int) -> int:\n    """Doc."""\n    ...\n'
    everything = tuple(Code)
    assert slim(source, docstrings=("all",), code=everything, path=STUB) == source
    assert (
        slim(source, comments=("all",), docstrings=("all",), code=everything, path=STUB)
        == source
    )
