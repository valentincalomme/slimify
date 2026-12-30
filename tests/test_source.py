"""Tests for the removal of single comments and docstrings."""

import ast
import io
import sysconfig
import tokenize
from pathlib import Path, PurePosixPath

import pytest
from hypothesis import example, given
from hypothesis import strategies as st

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

PARTS = [
    (),
    ("details",),
    ("private:all", "magic:sections"),
    ("sections", "doctests"),
    ("all",),
]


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


@pytest.mark.parametrize(
    ("before", "after"),
    [
        pytest.param("# note\nx = 1\n", "\nx = 1\n", id="own line"),
        pytest.param("x = 1  # note\n", "x = 1\n", id="end of line"),
        pytest.param("x = 1  # note", "x = 1", id="no newline at the end"),
        pytest.param("if x:\n    # note\n    y\n", "if x:\n\n    y\n", id="indented"),
        pytest.param("if x:\n# note\n    y\n", "if x:\n\n    y\n", id="outdented"),
        pytest.param("x = [\n    1,  # one\n]\n", "x = [\n    1,\n]\n", id="in a list"),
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
def test_removes_comment(before: str, after: str) -> None:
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
        pytest.param("#!/bin/python\n# coding: utf-8\nx\n", id="encoding on line 2"),
        pytest.param("# Copyright 2026 Ada\n\n# All rights.\nx\n", id="copyright"),
        pytest.param("# SPDX-License-Identifier: MIT\nx\n", id="SPDX"),
        pytest.param("x\n\n# Taken from y,\n# BSD licence.\nz\n", id="vendored code"),
        pytest.param("# slimify: skip-file\nx  # note\n", id="skipped file"),
        pytest.param("x  # slimify: keep\n", id="kept line"),
        pytest.param("x  # noqa  # slimify: keep\n", id="kept with another comment"),
        pytest.param("# slimify: keep-comments\nx  # note\n", id="kept comments"),
        pytest.param("", id="empty file"),
    ],
)
def test_leaves_alone(source: str) -> None:
    """What is not a comment stays, and so does what a file can't do without."""
    assert without_comments(source) == source


def test_licence_does_not_protect_other_comments() -> None:
    """Only the notice stays."""
    source = "# Copyright Ada\nx\n# note\ny\n"
    assert without_comments(source) == "# Copyright Ada\nx\n\ny\n"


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
            'def f():\n    """Doc."""\n', "def f():\n    pass\n", id="only a docstring"
        ),
        pytest.param(
            'def f():\n    """Doc.\n    """\n\nx\n',
            "def f():\n    pass\n\n\nx\n",
            id="only a docstring of several lines",
        ),
        pytest.param('def f(): "Doc."\n', "def f(): pass\n", id="on one line"),
        pytest.param(
            'def f(): "Doc."; return 1\n', "def f(): pass; return 1\n", id="semicolon"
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
def test_removes_docstring(before: str, after: str) -> None:
    """The docstring is gone, and every other line keeps its number."""
    assert without_docstrings(before) == after
    assert after.count("\n") == before.count("\n")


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
def test_keeps_docstring(source: str) -> None:
    """Other strings stay, and so do docstrings that the package shows."""
    assert without_docstrings(source) == source


def test_trims_docstring_in_place() -> None:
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


@pytest.mark.parametrize(
    ("comments", "gone"),
    [
        ((), []),
        (
            ("directives",),
            [
                "  # noqa: F401",
                "  # type: ignore[call-arg]  # it is untyped",
                "  # pylint: disable=invalid-name",
                "# fmt: off",
            ],
        ),
        (("todos",), ["# TODO: make it faster", "#   with a cache", "  # FIXME"]),
        (("# region*",), ["# region Tools"]),
        (
            ("# region*", "# A*"),
            [
                "# region Tools",
                "# A normal comment that mentions noqa and TODO.",
                "# Another comment.",
            ],
        ),
    ],
)
def test_removes_chosen_comments(comments: tuple[str, ...], gone: list[str]) -> None:
    """Only the chosen kinds go, and every other comment stays."""
    expected = MIXED
    for text in gone:
        assert expected.count(text) == 1
        expected = expected.replace(text, "")
    assert slim(MIXED, comments=comments) == expected


def test_todo_goes_on_only_on_its_own_lines() -> None:
    """A comment behind code is about that code, and spaces at the end don't count."""
    source = "# TODO: a\nx  #   b\n# TODO: c\n#   d\n#   e\n#f\n# region  \n"
    assert slim(source, comments=("todos",)) == "\nx  #   b\n\n\n\n#f\n# region  \n"
    assert slim("x  # a  \n", comments=("# a",)) == "x\n"
    assert slim("#   first\n", comments=("todos",)) == "#   first\n"


def test_chosen_kinds_add_up() -> None:
    """Directives and TODOs can go together, and licences stay whatever is chosen."""
    both = slim(MIXED, comments=("directives", "todos"))
    one = slim(MIXED, comments=("directives",))
    assert both == slim(one, comments=("todos",))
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
def test_knows_directives(comment: str) -> None:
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
def test_is_not_fooled_by_prose(comment: str) -> None:
    """A word that looks like a directive or a TODO is not one."""
    source = f"x  {comment}\n"
    assert slim(source, comments=("directives", "todos")) == source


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


def test_goes_on_after_a_docstring_that_stays() -> None:
    """Only the item with the comment is protected, not the ones around it."""
    kept = 'def a():  # slimify: keep\n    "A."\n    x\n'
    also = 'def b():\n    "B."  # slimify: keep\n    x\n'
    command = '@command()\n@other[0]\ndef c():\n    "C."\n    x\n'
    gone = 'def d():\n    "D."\n    x  # slimify: keep\n'
    source = kept + also + command + gone
    assert without_docstrings(source) == source.replace('    "D."', "")


def test_trimming_never_moves_code() -> None:
    """A statement behind a docstring stays on its line, so nothing is trimmed."""
    source = 'def f():\n    """Do.\n\n    Args:\n        a: b\n    """; run()\n'
    assert trimmed(source) == source


def test_edits_several_docstrings_with_windows_line_endings() -> None:
    """Each line keeps its ending, and no edit moves the next one."""
    source = 'def f():\r\n    """A\r\n    b."""\r\ndef g():\r\n    "C."\r\n    x\r\n'
    after = "def f():\r\n    pass\r\n\r\ndef g():\r\n\r\n    x\r\n"
    assert without_docstrings(source) == after


def test_names_the_owner_of_each_docstring() -> None:
    """The name is what a person would look for, also in another encoding."""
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
    assert find_docstrings(b"print 'x'", everything, path) == {}
    assert find_docstrings(source, Settings(), path) == {}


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


def docstrings_in(source: str) -> set[str]:
    """Return every docstring."""
    nodes = (ast.Module, ast.ClassDef, ast.FunctionDef)
    found = {
        ast.get_docstring(node)
        for node in ast.walk(ast.parse(source))
        if isinstance(node, nodes)
    }
    return {text for text in found if text}


@pytest.mark.parametrize(
    ("scope", "gone"),
    [
        ("modules", MODULE),
        ("classes", CLASSES),
        ("functions", FUNCTIONS),
        ("methods", METHODS),
        ("public", PUBLIC | MODULE),
        ("private", ITEMS - PUBLIC),
        ("magic", MAGIC),
        ("magic-methods", MAGIC),
        ("public-modules", MODULE),
        ("private-modules", set()),
        ("init-modules", set()),
        ("public-classes", {"Public class."}),
        ("private-classes", {"Private class."}),
        ("public-functions", {"Public."}),
        ("private-functions", FUNCTIONS - PUBLIC),
        ("public-methods", {"Public init.", "Public method."}),
        ("private-methods", METHODS - PUBLIC),
    ],
)
def test_docstring_scopes(scope: str, gone: set[str]) -> None:
    """Each scope takes the docstrings that it says, and no others."""
    assert scope in SETTINGS_SCOPES
    assert docstrings_in(SCOPES) == ITEMS | MODULE
    result = slim(SCOPES, docstrings=(f"{scope}:all",))
    assert (ITEMS | MODULE) - docstrings_in(result) == gone


@pytest.mark.parametrize(
    ("path", "scopes"),
    [
        ("demo/core.py", {"modules", "public", "public-modules"}),
        ("demo/__main__.py", {"modules", "public", "public-modules"}),
        ("demo/_core.py", {"modules", "private", "private-modules"}),
        ("demo/_vendor/x.py", {"modules", "private", "private-modules"}),
        ("demo/__init__.py", {"modules", "public", "public-modules", "init-modules"}),
        (
            "demo/_vendor/__init__.py",
            {"modules", "private", "private-modules", "init-modules"},
        ),
    ],
)
def test_module_scopes(path: str, scopes: set[str]) -> None:
    """The place of a module tells what it is. What is in it goes by its own name."""
    for scope in SETTINGS_SCOPES:
        result = slim(SCOPES, docstrings=(f"{scope}:all",), path=path)
        assert ("Module." not in docstrings_in(result)) == (scope in scopes), scope
    result = slim(SCOPES, docstrings=("private:all",), path="demo/_core.py")
    assert docstrings_in(result) == PUBLIC


def test_scopes_add_up() -> None:
    """A docstring loses the parts of every scope that it is in."""
    source = (
        'def _f():\n    """Do.\n\n    Args:\n        a: b\n\n'
        '    >>> 1\n    1\n\n    More."""\n'
    )
    both = slim(source, docstrings=("sections", "private:doctests"))
    assert both.rstrip() == 'def _f():\n    """Do.\n\n    More."""'
    assert slim(source, docstrings=("public:all", "magic:all")) == source


@pytest.mark.parametrize("docstrings", PARTS)
@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "latin-1"])
@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_keeps_encoding_and_line_endings(
    docstrings: tuple[str, ...], encoding: str, newline: str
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
    assert len(result) < len(source)
    assert result.startswith(b"\xef\xbb\xbf") == (encoding == "utf-8-sig")
    assert decoded.count(newline) == text.count("\n") == decoded.count("\n")
    assert decoded.endswith(f"    return 'é'{newline}")


def test_result_has_to_be_the_same_program(monkeypatch: pytest.MonkeyPatch) -> None:
    """A mistake in slimify never ends up in a wheel."""
    monkeypatch.setattr(_source, "is_same_program", lambda *_, **__: False)
    with pytest.raises(CannotSlimError, match="would not be the same program"):
        slim_source(b"x = 1  # note", Settings(comments=("all",)))


def test_source_that_can_not_be_read(monkeypatch: pytest.MonkeyPatch) -> None:
    """The parser and the tokenizer of some versions of Python don't always agree."""

    def fail(_: str) -> None:
        msg = "odd"
        raise tokenize.TokenError(msg)

    monkeypatch.setattr(_source, "_find_comments", fail)
    with pytest.raises(CannotSlimError, match="it can't be read: odd"):
        slim_source(b"x = 1  # note", Settings(comments=("all",)))
    assert split_source(b"x = 1  # note") is None


@pytest.mark.parametrize("source", [b"print 'hello'\n", b"x = 1\ry = 2\n", b"\xff = 1"])
def test_refuses_what_it_does_not_understand(source: bytes) -> None:
    """Such a file has to stay as it is."""
    with pytest.raises(CannotSlimError):
        slim_source(source, Settings(comments=("all",), docstrings=("all",)))


@pytest.mark.parametrize(
    ("before", "after"),
    [
        pytest.param(b"x = 1", b"x = 2", id="other value"),
        pytest.param(b"x = 1\ny = 2", b"x = 1\n\ny = 2", id="other line"),
        pytest.param(b"x = 1", b"x = (", id="broken"),
        pytest.param(b"def f():\n 'a'\n 'b'", b"def f():\n\n 'b'", id="new docstring"),
        pytest.param(
            b"'a'; from __future__ import annotations",
            b"pass; from __future__ import annotations",
            id="late future import",
        ),
    ],
)
def test_notices_another_program(before: bytes, after: bytes) -> None:
    """The check behind every change is not fooled."""
    assert is_same_program(before, before, docstrings=True)
    assert not is_same_program(before, after, docstrings=True)


STATEMENTS = st.sampled_from(
    [
        "x = 1",
        "x = '# no'",
        'x = """\n  # no\n"""',
        "x = [\n    1,\n  2]",
        "def f(a):\n    '''Doc # no.'''\n    return a",
        "class A:\n    'Doc.'",
        "if x:\n\ty = f'{x}#'",
        "x = 1 + \\\n    2",
    ]
)
COMMENTS = st.text(
    st.characters(exclude_categories=["C", "Zl", "Zp"]), max_size=12
).map("  #{}".format)


@example([("x = 1", "  #!", "  #!")], ())
@given(st.lists(st.tuples(STATEMENTS, COMMENTS, COMMENTS)), st.sampled_from(PARTS))
def test_any_program_stays_the_same(
    parts: list[tuple[str, str, str]], docstrings: tuple[str, ...]
) -> None:
    """Whatever is combined, comments go and the program stays."""
    source = "\n".join(
        f"{alone.strip()}\n{code}{behind}" for code, alone, behind in parts
    )
    settings = Settings(comments=("all",), docstrings=docstrings)
    result = slim_source(source.encode(), settings)
    assert is_same_program(source.encode(), result, docstrings=bool(docstrings))
    assert slim_source(result, settings) == result
    left = [
        token.string
        for token in tokenize.generate_tokens(io.StringIO(result.decode()).readline)
        if token.type == tokenize.COMMENT
        # This is how a script starts, so it has to stay.
        and not (token.start == (1, 0) and token.string.startswith("#!"))
    ]
    assert not [text for text in left if "slimify" not in text and text.isascii()]


STDLIB = sorted(Path(sysconfig.get_paths()["stdlib"]).glob("*.py"))


@pytest.mark.parametrize("docstrings", [("sections", "doctests"), ("all",)])
def test_standard_library_stays_the_same(docstrings: tuple[str, ...]) -> None:
    """Real code of every style is slimmed without falling back to the original."""
    assert len(STDLIB) > 100
    settings = Settings(comments=("all",), docstrings=docstrings)
    before = after = 0
    for path in STDLIB:
        source = path.read_bytes()
        result = slim_source(source, settings)
        assert result.count(b"\n") == source.count(b"\n"), path
        ast.parse(result)
        before += len(source)
        after += len(result)
    assert after < before * 0.9
