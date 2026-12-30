"""Tests for removing docstrings from code, or parts of them."""

import pytest

from tests.source.helpers import slim


def without_docstrings(source: str) -> str:
    """Remove docstrings only."""
    return slim(source, docstrings=("all",))


def trimmed(source: str) -> str:
    """Trim docstrings only."""
    return slim(source, docstrings=("sections",))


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
