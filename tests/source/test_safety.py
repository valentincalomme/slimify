"""Tests for leaving code alone when it can't be slimmed safely."""

import ast
import itertools
import sysconfig
import tokenize
from pathlib import Path
from types import CodeType

import pytest

from slimify import _code, _layout, _module, _source
from slimify._module import is_same_tree
from slimify._source import (
    CannotSlimError,
    is_same_program,
    slim_source,
    split_source,
)
from slimify._target import find_target
from slimify.settings import Code, Settings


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

        monkeypatch.setattr(_module, "_find_comments", fail)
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

    @pytest.mark.parametrize("kind", ["asserts", "spaces", "lines"])
    @pytest.mark.parametrize(
        "result", [pytest.param("other", id="other"), pytest.param("(", id="broken")]
    )
    def test_refuses_code_that_is_not_what_it_expects(
        self, monkeypatch: pytest.MonkeyPatch, kind: str, result: str
    ) -> None:
        """Each step has a check of its own."""
        monkeypatch.setattr(_code._Remover, "apply", lambda _: result)
        monkeypatch.setattr(_layout, "_write", lambda *_, **__: [result])
        with pytest.raises(CannotSlimError, match="would not be the"):
            slim_source(b"assert x", Settings(code=(kind,)))

    def test_refuses_what_only_the_compiler_notices(self) -> None:
        """The inner function needs a name from code that never runs."""
        source = (
            b"from typing import TYPE_CHECKING\n"
            b"def f():\n    if TYPE_CHECKING:\n        x = 1\n"
            b"    def g():\n        nonlocal x\n"
        )
        with pytest.raises(CannotSlimError, match="expected program"):
            slim_source(source, Settings(code=("type-checking",)))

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


class TestSameTree:
    """Comparing two trees gives the same answer as comparing their text."""

    @pytest.mark.parametrize(
        ("before", "after"),
        [
            pytest.param("x = 1", "x  =  1", id="only the position"),
            pytest.param("x = 1", "\nx = 1", id="only the line"),
            pytest.param("f(1)", "f(\n1)", id="only the line of a part"),
            pytest.param("x = 1", "x = 1.0", id="integer and float"),
            pytest.param("x = 1", "x = True", id="integer and boolean"),
            pytest.param("x = 'a'", "x = b'a'", id="text and bytes"),
            pytest.param("x = 'a'", "x = u'a'", id="text with a prefix"),
            pytest.param("x = 1000", "x = 1001", id="other number"),
            pytest.param("x", "y", id="other name"),
            pytest.param("f(a)", "f(a, a)", id="more arguments"),
            pytest.param("return_ = a", "return_: a", id="other statement"),
            pytest.param("a + b", "a - b", id="other operator"),
            pytest.param("def f(): x", "def f() -> x: x", id="part that is optional"),
        ],
    )
    def test_agrees_with_the_text(
        self, before: str, after: str, subtests: pytest.Subtests
    ) -> None:
        """That text has everything that Python knows of a tree, but is slow to make."""
        old, new = ast.parse(before), ast.parse(after)
        for positions in (False, True):
            with subtests.test(positions=positions):
                same = dump(old, positions=positions) == dump(new, positions=positions)
                assert is_same_tree(old, new, positions=positions) == same
                assert is_same_tree(old, ast.parse(before), positions=positions)

    def test_notices_a_zero_with_another_sign(self) -> None:
        """Python calls them equal, but a division shows the difference."""
        assert not is_same_tree(ast.Constant(0.0), ast.Constant(-0.0))

    def test_can_look_at_the_lines_of_statements_only(self) -> None:
        """Tracebacks and coverage need those, and columns may change."""
        tree = ast.parse("f(1)")
        assert is_same_tree(tree, ast.parse("f( 1)"), lines=True)
        assert not is_same_tree(tree, ast.parse("\nf(1)"), lines=True)


def dump(tree: ast.AST, *, positions: bool) -> str:
    """Return the text to compare with."""
    return ast.dump(tree, include_attributes=positions)


# Not the installed copy, which can be slimmed already
SLIMIFY = sorted((Path(__file__).parents[2] / "src" / "slimify").glob("*.py"))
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

    def test_standard_library_without_every_kind_of_code(
        self, subtests: pytest.Subtests
    ) -> None:
        """Each step compares its result with the program that it should be."""
        target = find_target("demo-1.0-cp313-cp313-win_amd64.whl", "")
        settings = Settings(("all",), ("all",), tuple(Code))
        before = after = 0
        for path in STDLIB:
            source = path.read_bytes()
            before += len(source)
            with subtests.test(path.name):
                after += len(slim_source(source, settings, target=target))
        assert after < before * 0.7, "less than 30% was removed"

    def test_hints_of_local_variables_do_nothing(self) -> None:
        """Python makes the same instructions without them."""
        settings = Settings(code=("local-hints",))
        changed = 0
        for path in itertools.chain(STDLIB, SLIMIFY):
            source = path.read_bytes()
            result = slim_source(source, settings)
            changed += result != source
            assert instructions(result) == instructions(source), path.name
        assert changed > 5, "too little code has such hints"


def instructions(source: bytes) -> list[tuple[object, ...]]:
    """Return what Python runs for a source, and for each function in it."""
    queue = [compile(source, "x", "exec", dont_inherit=True)]
    found: list[tuple[object, ...]] = []
    while queue:
        code = queue.pop()
        inner = [c for c in code.co_consts if isinstance(c, CodeType)]
        others = [repr(c) for c in code.co_consts if not isinstance(c, CodeType)]
        found.append((code.co_name, code.co_code, others, code.co_varnames))
        queue += inner
    return found
