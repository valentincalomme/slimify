"""Tests for removing spaces and line breaks."""

import pytest

from tests.source.helpers import slim


class TestSpaces:
    """Every line stays, with as little on it as possible."""

    @pytest.mark.parametrize(
        ("before", "after"),
        [
            pytest.param("x = a + 1\n", "x=a+1\n", id="operators"),
            pytest.param("if a:\n    b\n\n    c\n", "if a:\n b\n\n c\n", id="indented"),
            pytest.param("if a:\n\tif b:\n\t\tc\n", "if a:\n if b:\n  c\n", id="tabs"),
            pytest.param(
                "return_ = a if b else 'c'\n", "return_=a if b else'c'\n", id="words"
            ),
            pytest.param("x = 1 .real\n", "x=1 .real\n", id="dot behind a number"),
            pytest.param("x = a . b\n", "x=a.b\n", id="dot behind a name"),
            pytest.param("x = 0 if a else 1\n", "x=0 if a else 1\n", id="numbers"),
            pytest.param("x = 'a  b'\n", "x='a  b'\n", id="string"),
            pytest.param(
                "x = f'{a !r}  {b}' f''\n", "x=f'{a !r}  {b}'f''\n", id="f-string"
            ),
            pytest.param(
                "x = f'{f\"{a} \"} '\n", "x=f'{f\"{a} \"} '\n", id="f-string inside"
            ),
            pytest.param("x = 1  # note\n", "x=1 # note\n", id="comment"),
            pytest.param("x = 1 + \\\n    2\n", "x=1+\\\n2\n", id="backslash"),
            pytest.param(
                "x = [\n    1,\n    2,\n]\n", "x=[\n1,\n2,\n]\n", id="brackets"
            ),
            pytest.param("x = 1   \r\n  \r\ny\r\n", "x=1\r\n\r\ny\r\n", id="Windows"),
            pytest.param(
                "é = 1 if é else é\n", "é=1 if é else é\n", id="wide characters"
            ),
            pytest.param("x = 1", "x=1", id="no newline at the end"),
        ],
    )
    def test_go(self, before: str, after: str) -> None:
        """Only those between two words have to stay."""
        assert slim(before, code=("spaces",)) == after


class TestLines:
    """Lines go too, so that the numbers of the ones below change."""

    @pytest.mark.parametrize(
        ("before", "after"),
        [
            pytest.param("\n\na = 1\n\n\nb\n\n", "a = 1\nb\n", id="empty lines"),
            pytest.param("a = [\n    1,\n    2,\n]\n", "a = [1,2,]\n", id="brackets"),
            pytest.param(
                "a = (b\n    if c\n    else d)\n", "a = (b if c else d)\n", id="words"
            ),
            pytest.param("a = 1 + \\\n    2\n", "a = 1 +2\n", id="backslash"),
            pytest.param(
                "a = '''b\n\n    c'''\n", "a = '''b\n\n    c'''\n", id="string"
            ),
            pytest.param(
                "if a:\n    b\n\n    c\n", "if a:\n    b\n    c\n", id="indented"
            ),
            pytest.param("a\r\n\r\nb\r\n", "a\r\nb\r\n", id="Windows"),
            pytest.param(
                "f(\n    a,  # one\n    # two\n    b,\n)\n",
                "f(a,  # one\n    # two\n    b,)\n",
                id="comments in brackets",
            ),
            pytest.param(
                "# TODO: a\n\n\n#   b\n\nc\n",
                "# TODO: a\n\n#   b\nc\n",
                id="comments apart",
            ),
            pytest.param("", "", id="empty file"),
        ],
    )
    def test_go(self, before: str, after: str) -> None:
        """Each statement starts on a line of its own."""
        assert slim(before, code=("lines",)) == after


def test_both_leave_little() -> None:
    """The two kinds are made to be used together."""
    source = (
        "def f(\n    a,\n    b=1,\n):\n    # note\n\n    return [\n        a,\n    ]\n"
    )
    assert slim(source, code=("spaces", "lines")) == (
        "def f(a,b=1,):\n# note\n return[a,]\n"
    )


def test_a_skipped_file_stays_as_it_is() -> None:
    """The comment for that works for every setting."""
    source = "# slimify: skip-file\nx = 1\n"
    assert slim(source, code=("spaces", "lines")) == source
