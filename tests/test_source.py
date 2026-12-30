"""Tests for the removal of single comments and docstrings."""

import ast
import sysconfig
import tokenize
from pathlib import Path, PurePosixPath

import pytest

from slimify import _source
from slimify._source import (
    CannotSlimError,
    find_docstrings,
    is_same_program,
    slim_source,
    split_source,
)
from slimify.settings import SCOPES as SETTINGS_SCOPES
from slimify.settings import Settings


def slim(
    source: str,
    *,
    comments: tuple[str, ...] = (),
    docstrings: tuple[str, ...] = (),
    path: str = "demo/core.py",
) -> str:
    """Slim a source with these settings."""
    settings = Settings(comments, docstrings)
    return slim_source(source.encode(), settings, PurePosixPath(path)).decode()


def without_comments(source: str) -> str:
    """Remove comments only."""
    return slim(source, comments=("all",))


def without_docstrings(source: str) -> str:
    """Remove docstrings only."""
    return slim(source, docstrings=("all",))


def trimmed(source: str) -> str:
    """Trim docstrings only."""
    return slim(source, docstrings=("sections",))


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


class TestRemovingEveryDocstring:
    """With `docstrings = "all"`, code stays on its line and keeps working."""

    @pytest.mark.parametrize(
        ("before", "after"),
        [
            pytest.param('"""Doc."""\nx = 1\n', "\nx = 1\n", id="module"),
            pytest.param('"""Doc."""\n', "\n", id="module with nothing else"),
            pytest.param(
                'def f():\n    """Doc."""\n    return 1\n',
                "def f():\n\n    return 1\n",
                id="function",
            ),
            pytest.param(
                'async def f():\n    """Doc."""\n    return 1\n',
                "async def f():\n\n    return 1\n",
                id="async function",
            ),
            pytest.param(
                "class A:\n    'Doc.'\n    x = 1\n",
                "class A:\n\n    x = 1\n",
                id="class",
            ),
            pytest.param(
                'def f():\n    """Doc.\n\n    More.\n    """\n    return 1\n',
                "def f():\n\n\n\n\n    return 1\n",
                id="several lines",
            ),
            pytest.param(
                'def f():\n    """Doc."""\n',
                "def f():\n    pass\n",
                id="only a docstring",
            ),
            pytest.param(
                'def f():\n    """Doc.\n    """\n\nx\n',
                "def f():\n    pass\n\n\nx\n",
                id="only a docstring of several lines",
            ),
            pytest.param('def f(): "Doc."\n', "def f(): pass\n", id="on one line"),
            pytest.param(
                'def f(): "Doc."; return 1\n',
                "def f(): pass; return 1\n",
                id="semicolon",
            ),
            pytest.param(
                'def f():\n    "Doc."\n    "Other."\n',
                'def f():\n    pass\n    "Other."\n',
                id="the next string does not become the docstring",
            ),
            pytest.param(
                'def f():\n    ("A"\n     "B")\n    return 1\n',
                "def f():\n\n\n    return 1\n",
                id="in parentheses",
            ),
            pytest.param(
                'def f():\n    """Doc."""  # note\n    return 1\n',
                "def f():\n    # note\n    return 1\n",
                id="with a comment behind it",
            ),
            pytest.param(
                '"""Doc."""\nfrom __future__ import annotations\n',
                "\nfrom __future__ import annotations\n",
                id="before a future import",
            ),
            pytest.param(
                'def é(): "É"; return "é"\n', 'def é(): pass; return "é"\n', id="wide"
            ),
        ],
    )
    def test_removes_only_the_docstring(self, before: str, after: str) -> None:
        """Every other line keeps its number, so tracebacks stay right."""
        assert after.count("\n") == before.count("\n"), "the example moves lines"
        assert without_docstrings(before) == after

    @pytest.mark.parametrize(
        "source",
        [
            pytest.param('x = """Not a docstring."""\n', id="assigned string"),
            pytest.param('x = 1\n"""About x."""\n', id="string after an attribute"),
            pytest.param('def f():\n    f"""{x}"""\n', id="f-string"),
            pytest.param('def f():\n    b"""x"""\n', id="bytes"),
            pytest.param(
                '"""Usage: x"""\nprint(__doc__)\n', id="module that shows its own"
            ),
            pytest.param(
                '@click.command()\ndef f():\n    """Help."""\n    run()\n', id="click"
            ),
            pytest.param(
                '@app.command\ndef f():\n    """Help."""\n    run()\n', id="typer"
            ),
            pytest.param(
                'def f():  # slimify: keep\n    """Doc."""\n    run()\n', id="kept item"
            ),
            pytest.param(
                'def f():\n    """Doc."""  # slimify: keep\n    run()\n',
                id="kept docstring",
            ),
            pytest.param('"""Doc."""  # slimify: keep\n', id="kept module docstring"),
            pytest.param('def f():\n    """a\n    b"""; run()\n', id="would move code"),
        ],
    )
    def test_keeps_strings_that_are_needed(self, source: str) -> None:
        """Other strings stay, and so do docstrings that the package shows."""
        assert without_docstrings(source) == source

    def test_goes_on_after_a_docstring_that_stays(self) -> None:
        """Only the item with the comment is protected, not the ones around it."""
        kept = 'def a():  # slimify: keep\n    "A."\n    x\n'
        also = 'def b():\n    "B."  # slimify: keep\n    x\n'
        command = '@command()\n@other[0]\ndef c():\n    "C."\n    x\n'
        gone = 'def d():\n    "D."\n    x  # slimify: keep\n'
        source = kept + also + command + gone
        assert without_docstrings(source) == source.replace('    "D."', "")

    def test_edits_several_with_windows_line_endings(self) -> None:
        """Each line keeps its ending, and no edit moves the next one."""
        source = (
            'def f():\r\n    """A\r\n    b."""\r\ndef g():\r\n    "C."\r\n    x\r\n'
        )
        after = "def f():\r\n    pass\r\n\r\ndef g():\r\n\r\n    x\r\n"
        assert without_docstrings(source) == after


class TestTrimmingDocstrings:
    """Parts of a docstring can go without moving the code behind it."""

    def test_code_keeps_its_line(self) -> None:
        """The sections go, and the code after the docstring keeps its line."""
        before = (
            "def f(a):\n"
            '    """Do it.\n'
            "\n"
            "    Args:\n"
            "        a: One.\n"
            '    """\n'
            "    return a\n"
        )
        after = 'def f(a):\n    """Do it."""\n\n\n\n\n    return a\n'
        assert trimmed(before) == after

    def test_leaves_a_docstring_with_code_behind_it(self) -> None:
        """A statement behind a docstring stays on its line, so nothing is trimmed."""
        source = 'def f():\n    """Do.\n\n    Args:\n        a: b\n    """; run()\n'
        assert trimmed(source) == source


SCOPES = '''\
"""Module."""
def run():
    """Public."""
    def inner():
        """Local."""
        return 1
    return inner
def _helper():
    """Private."""
    return 1
class Tool:
    """Public class."""
    def __init__(self):
        """Public init."""
        self.x = 1
    def _reset(self):
        """Private method."""
        return 1
    def go(self):
        """Public method."""
        return 1
class _Hidden:
    """Private class."""
    def run(self):
        """Method of a private class."""
        return 1
    def __len__(self):
        """Magic of a private class."""
        return 1
if x:
    def _late():
        """Private in a branch."""
        return 1
'''
MODULE = {"Module."}
CLASSES = {"Public class.", "Private class."}
METHODS = {"Public init.", "Public method.", "Private method."}
METHODS |= {"Method of a private class.", "Magic of a private class."}
FUNCTIONS = {"Public.", "Local.", "Private.", "Private in a branch."}
ITEMS = CLASSES | METHODS | FUNCTIONS
PUBLIC = {"Public.", "Public class.", "Public init.", "Public method."}
MAGIC = {"Public init.", "Magic of a private class."}
GONE: dict[str, set[str]] = {
    "modules": MODULE,
    "classes": CLASSES,
    "functions": FUNCTIONS,
    "methods": METHODS,
    "public": PUBLIC | MODULE,
    "private": ITEMS - PUBLIC,
    "magic": MAGIC,
    "magic-methods": MAGIC,
    "public-modules": MODULE,
    "private-modules": set(),
    "init-modules": set(),
    "public-classes": {"Public class."},
    "private-classes": {"Private class."},
    "public-functions": {"Public."},
    "private-functions": FUNCTIONS - PUBLIC,
    "public-methods": {"Public init.", "Public method."},
    "private-methods": METHODS - PUBLIC,
}
SCOPES_OF_PATHS = {
    "demo/core.py": {"modules", "public", "public-modules"},
    "demo/__main__.py": {"modules", "public", "public-modules"},
    "demo/_core.py": {"modules", "private", "private-modules"},
    "demo/_vendor/x.py": {"modules", "private", "private-modules"},
    "demo/__init__.py": {"modules", "public", "public-modules", "init-modules"},
    "demo/_vendor/__init__.py": {
        "modules",
        "private",
        "private-modules",
        "init-modules",
    },
}


def docstrings_in(source: str) -> set[str]:
    """Return every docstring."""
    nodes = (ast.Module, ast.ClassDef, ast.FunctionDef)
    found = {
        ast.get_docstring(node)
        for node in ast.walk(ast.parse(source))
        if isinstance(node, nodes)
    }
    return {text for text in found if text}


class TestDocstringScopes:
    """Scopes choose docstrings by what they describe, and where that is."""

    @pytest.mark.parametrize("scope", GONE)
    def test_takes_only_the_docstrings_in_the_scope(self, scope: str) -> None:
        """Every other docstring stays."""
        result = slim(SCOPES, docstrings=(f"{scope}:all",))
        assert docstrings_in(SCOPES) - docstrings_in(result) == GONE[scope]

    def test_every_scope_and_docstring_has_an_example(
        self, subtests: pytest.Subtests
    ) -> None:
        """Otherwise, the test above would leave something out."""
        with subtests.test("scopes"):
            assert GONE.keys() == set(SETTINGS_SCOPES)
        with subtests.test("docstrings"):
            assert docstrings_in(SCOPES) == ITEMS | MODULE

    @pytest.mark.parametrize("path", SCOPES_OF_PATHS)
    def test_path_decides_the_scopes_of_a_module(
        self, path: str, subtests: pytest.Subtests
    ) -> None:
        """A private folder makes all modules in it private."""
        for scope in SETTINGS_SCOPES:
            result = slim(SCOPES, docstrings=(f"{scope}:all",), path=path)
            is_gone = "Module." not in docstrings_in(result)
            with subtests.test(scope):
                assert is_gone == (scope in SCOPES_OF_PATHS[path]), (
                    f"the docstring of {path} was {'removed' if is_gone else 'kept'}"
                )

    def test_public_code_in_a_private_module_is_public(self) -> None:
        """What is in a module goes by its own name, since others can import it."""
        result = slim(SCOPES, docstrings=("private:all",), path="demo/_core.py")
        assert docstrings_in(result) == PUBLIC

    def test_scopes_add_up(self, subtests: pytest.Subtests) -> None:
        """A docstring loses the parts of every scope that it is in."""
        source = (
            'def _f():\n    """Do.\n\n    Args:\n        a: b\n\n'
            '    >>> 1\n    1\n\n    More."""\n'
        )
        with subtests.test("two scopes that it is in"):
            both = slim(source, docstrings=("sections", "private:doctests"))
            assert both.rstrip() == 'def _f():\n    """Do.\n\n    More."""'
        with subtests.test("two scopes that it is not in"):
            assert slim(source, docstrings=("public:all", "magic:all")) == source

    def test_names_the_owner_of_each_docstring(self) -> None:
        """Reports name what a person would look for, also in another encoding."""
        source = b"""# coding: latin-1
'\xe9'
class A:
    if x:
        def f():
            'Doc.'
            class B: 'Doc.'
def g():  # slimify: keep
    'Doc.'
"""
        everything = Settings(docstrings=("all",))
        path = PurePosixPath("a.py")
        assert find_docstrings(source, everything, path) == {
            2: "the module",
            6: "A.f",
            7: "A.f.B",
        }

    @pytest.mark.parametrize(
        ("source", "docstrings"),
        [
            pytest.param(b"print 'x'", ("all",), id="code that can't be parsed"),
            pytest.param(b"'Doc.'", (), id="docstrings that have to stay"),
        ],
    )
    def test_finds_nothing_that_can_not_go(
        self, source: bytes, docstrings: tuple[str, ...]
    ) -> None:
        """What slimming leaves alone is not listed either."""
        settings = Settings(docstrings=docstrings)
        assert find_docstrings(source, settings, PurePosixPath("a.py")) == {}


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
        "directive", ["keep", "keep-comments", "keep-docstrings", "skip-file"]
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


class TestSafety:
    """A file that slimify can't change safely stays as it is."""

    @pytest.mark.parametrize(
        "source",
        [
            pytest.param(b"print 'hello'\n", id="Python 2"),
            pytest.param(b"x = 1\ry = 2\n", id="line endings of old Macs"),
            pytest.param(b"\xff = 1", id="not UTF-8"),
            pytest.param(b"x = " + b"+".join([b"1"] * 1500), id="a very long sum"),
        ],
    )
    def test_refuses_what_it_does_not_understand(self, source: bytes) -> None:
        """An error tells the caller to leave the file alone."""
        with pytest.raises(CannotSlimError):
            slim_source(source, Settings(comments=("all",), docstrings=("all",)))

    def test_refuses_what_the_tokenizer_can_not_read(
        self, monkeypatch: pytest.MonkeyPatch, subtests: pytest.Subtests
    ) -> None:
        """In some versions of Python, the parser accepts more than the tokenizer."""

        def fail(_: str) -> None:
            msg = "odd"
            raise tokenize.TokenError(msg)

        monkeypatch.setattr(_source, "_find_comments", fail)
        with (
            subtests.test("slimming"),
            pytest.raises(CannotSlimError, match="it can't be read: odd"),
        ):
            slim_source(b"x = 1  # note", Settings(comments=("all",)))
        with subtests.test("dividing into parts"):
            assert split_source(b"x = 1  # note") is None

    def test_refuses_a_result_that_is_another_program(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A mistake in slimify never ends up in a wheel."""
        monkeypatch.setattr(_source, "is_same_program", lambda *_, **__: False)
        with pytest.raises(CannotSlimError, match="would not be the same program"):
            slim_source(b"x = 1  # note", Settings(comments=("all",)))

    @pytest.mark.parametrize(
        ("before", "after"),
        [
            pytest.param(b"x = 1", b"x = 2", id="other value"),
            pytest.param(b"x = 1\ny = 2", b"x = 1\n\ny = 2", id="other line"),
            pytest.param(b"x = 1", b"x = (", id="broken"),
            pytest.param(
                b"def f():\n 'a'\n 'b'", b"def f():\n\n 'b'", id="new docstring"
            ),
            pytest.param(
                b"'a'; from __future__ import annotations",
                b"pass; from __future__ import annotations",
                id="late future import",
            ),
        ],
    )
    def test_notices_another_program(self, before: bytes, after: bytes) -> None:
        """The check behind every change is not fooled."""
        assert is_same_program(before, before, docstrings=True), (
            "code should be the same program as itself"
        )
        assert not is_same_program(before, after, docstrings=True), (
            "the difference was not noticed"
        )


STDLIB = sorted(Path(sysconfig.get_paths()["stdlib"]).glob("*.py"))


class TestRealCode:
    """Files come in every style and encoding, and slimming respects that."""

    @pytest.mark.parametrize(
        "docstrings",
        [
            pytest.param((), id="docstrings stay"),
            pytest.param(("details",), id="without details"),
            pytest.param(("private:all", "magic:sections"), id="with scopes"),
            pytest.param(("sections", "doctests"), id="without sections and doctests"),
            pytest.param(("all",), id="without docstrings"),
        ],
    )
    @pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "latin-1"])
    @pytest.mark.parametrize(
        "newline", [pytest.param("\n", id="LF"), pytest.param("\r\n", id="CRLF")]
    )
    def test_keeps_encoding_and_line_endings(
        self,
        docstrings: tuple[str, ...],
        encoding: str,
        newline: str,
        subtests: pytest.Subtests,
    ) -> None:
        """A file is written back the way that it was read."""
        name = "latin-1" if encoding == "latin-1" else "utf-8"
        text = (
            f"# coding: {name}\n"
            "def f(a):\n"
            '    """É.\n\n    Args:\n        a: One.\n    """\n'
            "    return 'é'  # é\n"
        )
        source = text.replace("\n", newline).encode(encoding)
        settings = Settings(comments=("all",), docstrings=docstrings)
        result = slim_source(source, settings)
        decoded = result.decode(encoding)
        assert len(result) < len(source), "nothing was removed"
        with subtests.test("byte order mark"):
            has_mark = result.startswith(b"\xef\xbb\xbf")
            assert has_mark == (encoding == "utf-8-sig")
        with subtests.test("line endings"):
            assert decoded.count(newline) == text.count("\n") == decoded.count("\n")
        with subtests.test("letters outside ASCII"):
            assert decoded.endswith(f"    return 'é'{newline}")

    @pytest.mark.parametrize(
        "docstrings",
        [
            pytest.param(("sections", "doctests"), id="without sections and doctests"),
            pytest.param(("all",), id="without docstrings"),
        ],
    )
    def test_standard_library_stays_the_same(
        self, docstrings: tuple[str, ...], subtests: pytest.Subtests
    ) -> None:
        """Real code of every style is slimmed without falling back to the original."""
        assert len(STDLIB) > 100, "the standard library was not found"
        settings = Settings(comments=("all",), docstrings=docstrings)
        before = after = 0
        for path in STDLIB:
            source = path.read_bytes()
            before += len(source)
            with subtests.test(path.name):
                # This raises an error if the result would be another program
                result = slim_source(source, settings)
                assert result.count(b"\n") == source.count(b"\n"), "lines moved"
                ast.parse(result)
                after += len(result)
        assert after < before * 0.9, "less than 10% was removed"
