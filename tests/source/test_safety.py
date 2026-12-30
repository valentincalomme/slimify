"""Tests for leaving code alone when it can't be slimmed safely."""

import ast
import sysconfig
import tokenize
from pathlib import Path

import pytest

from slimify import _source
from slimify._source import (
    CannotSlimError,
    is_same_program,
    slim_source,
    split_source,
)
from slimify.settings import Settings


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
