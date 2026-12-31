"""Rules for slimming code, whatever it looks like."""

import ast
import io
import tokenize
from collections.abc import Iterable

import pytest
from hypothesis import example, given, reject
from hypothesis import strategies as st

from slimify._source import CannotSlimError, is_same_program, slim_source, split_source
from slimify._trim import trim_docstring, trim_text
from slimify.settings import Code, Docstrings, Settings

EVERYTHING = Settings(comments=("all",), docstrings=("all",))

DOC_LINES = st.sampled_from(
    [
        "",
        "Text.",
        "Args:",
        "Returns:",
        "Returns",
        "-------",
        "Parameters",
        "Notes",
        "Example:",
        "Examples",
        ">>> f(1)",
        "... x",
        "1",
        "```python",
        "```",
        ":param a: One.",
        "a: One.",
        "Back\\slash",
        'It\'s "quoted"',
        "é",
    ]
)
DOCS = st.lists(st.tuples(st.sampled_from(["", "    ", "        "]), DOC_LINES)).map(
    lambda lines: "\n".join(indent + line for indent, line in lines)
)
PARTS = st.sets(st.sampled_from(Docstrings).filter(lambda part: part != Docstrings.ALL))


def is_part_of(few: Iterable[str], many: Iterable[str]) -> bool:
    """Tell whether all of these are among the others, in the same order."""
    remaining = iter(many)
    return all(item in remaining for item in few)


class TestDocstrings:
    """Trimming takes lines away, and never writes new ones."""

    @given(DOCS, PARTS)
    def test_trimming_only_leaves_lines_out(self, text: str, parts: set[str]) -> None:
        """No line is changed or moved, and the summary always stays."""
        before = text.rstrip().split("\n")
        after = trim_text(text, parts).rstrip().split("\n")
        assert is_part_of(
            [line.rstrip() for line in after], [x.rstrip() for x in before]
        ), "a line was changed or moved"
        assert after[0].rstrip() == before[0].rstrip(), "the summary changed"

    @pytest.mark.filterwarnings("ignore:.*invalid escape sequence")
    @given(DOCS, PARTS, st.sampled_from(['"""', "'''", 'r"""']))
    def test_trimmed_literal_means_the_trimmed_text(
        self, text: str, parts: set[str], quotes: str
    ) -> None:
        """The source of a docstring is cut in the same way as what it stands for."""
        literal = f"{quotes}{text}{quotes[-3:]}"
        try:
            value = eval(literal)
        except SyntaxError:
            reject()
        result = trim_docstring(literal, parts)
        assert eval(result) in {value, trim_text(value, parts)}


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
CHOICES = st.sampled_from(
    [
        (),
        ("details",),
        ("private:all", "magic:sections"),
        ("sections", "doctests"),
        ("all",),
    ]
)


def find_comment_texts(source: str) -> list[str]:
    """Return every comment, in order."""
    tokens = tokenize.generate_tokens(io.StringIO(source).readline)
    return [token.string for token in tokens if token.type == tokenize.COMMENT]


class TestSourceCode:
    """Whatever the code looks like, it stays the same program."""

    @example([("x = 1", "  #!", "  #!")], ())
    @given(st.lists(st.tuples(STATEMENTS, COMMENTS, COMMENTS)), CHOICES)
    def test_any_program_stays_the_same(
        self, parts: list[tuple[str, str, str]], docstrings: tuple[str, ...]
    ) -> None:
        """Whatever is combined, comments go and the program stays."""
        source = "\n".join(
            f"{alone.strip()}\n{code}{behind}" for code, alone, behind in parts
        )
        settings = Settings(comments=("all",), docstrings=docstrings)
        result = slim_source(source.encode(), settings)
        assert is_same_program(source.encode(), result, docstrings=bool(docstrings)), (
            "it became another program"
        )
        assert slim_source(result, settings) == result, "slimming twice removes more"
        left = [
            token.string
            for token in tokenize.generate_tokens(io.StringIO(result.decode()).readline)
            if token.type == tokenize.COMMENT
            # This is how a script starts, so it has to stay.
            and not (token.start == (1, 0) and token.string.startswith("#!"))
        ]
        assert [
            text for text in left if "slimify" not in text and text.isascii()
        ] == [], "comments were left"

    @given(
        st.lists(st.tuples(STATEMENTS, COMMENTS)),
        st.sets(st.sampled_from([Code.SPACES, Code.LINES]), min_size=1),
    )
    def test_less_space_is_the_same_program(
        self, parts: list[tuple[str, str]], kinds: set[Code]
    ) -> None:
        """Every comment is still there, in the same order."""
        source = "\n\n".join(f"{code}{behind}" for code, behind in parts)
        result = slim_source(source.encode(), Settings(code=tuple(kinds))).decode()
        assert ast.dump(ast.parse(result)) == ast.dump(ast.parse(source))
        assert find_comment_texts(result) == find_comment_texts(source)

    @given(
        st.text(max_size=60) | st.binary(max_size=60).map(lambda b: b.decode("latin-1"))
    )
    @example("x = 1\x0c# a\n")
    @example("\ufeff# a")
    def test_any_text_is_slimmed_or_refused(self, text: str) -> None:
        """Something that is not Python never gives another error."""
        source = text.encode(errors="surrogatepass")
        split_source(source)
        try:
            result = slim_source(source, EVERYTHING)
        except CannotSlimError:
            return
        assert len(result) <= len(source) + len(b"pass"), "the code became longer"
        assert result.count(b"\n") == source.count(b"\n"), "lines moved"
