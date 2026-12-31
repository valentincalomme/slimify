"""Take out the spaces and line breaks of a module that Python can do without."""

# Several statements on one line, with `;` in between, make most wheels a little larger:
# https://valentincalomme.github.io/slimify/contributing/decisions/#no-more-than-one-statement-on-a-line

import ast
import io
import tokenize
from collections.abc import Container, Iterator
from dataclasses import dataclass

from slimify._module import CannotSlimError, read_module
from slimify._references import parse
from slimify.settings import Code

# Python has a token for each part of these since versions 3.12 and 3.14. Every version
# has to give the same result, so they are always copied as a whole.
STRING_STARTS = frozenset({"FSTRING_START", "TSTRING_START"})
STRING_ENDS = frozenset({"FSTRING_END", "TSTRING_END"})
BLANK = " \t\f"


def compact(source: bytes, kinds: Container[str]) -> bytes:
    r"""Return the source without the `spaces` or `lines` that it doesn't need.

    Raises `CannotSlimError` if the result would not be the same program.

    >>> source = b"if a:\n    b = [\n        1,\n    ]\n\n    c = 2\n"
    >>> compact(source, ["spaces"])
    b'if a:\n b=[\n1,\n]\n\n c=2\n'
    >>> compact(source, ["spaces", "lines"])
    b'if a:\n b=[1,]\n c=2\n'
    """
    spaces, lines = Code.SPACES in kinds, Code.LINES in kinds
    if not spaces and not lines:
        return source
    module = read_module(source)
    text = "\n".join(module.lines)
    parts = list(_write(text, spaces=spaces, lines=lines))
    result = "".join(parts).encode(module.encoding)
    new = parse(result)
    if (
        new is None
        or ast.dump(module.tree) != ast.dump(new)
        # Tracebacks have to stay right, unless someone gave that up.
        or (not lines and _line_numbers(module.tree) != _line_numbers(new))
    ):
        msg = "the result would not be the same program"
        raise CannotSlimError(msg)
    return result


@dataclass(frozen=True)
class _Token:
    text: str
    gap: str
    """The space between the token before this one and this one."""
    level: int | None
    """How far the statement that starts here is indented, or None if none does."""

    @property
    def is_comment(self) -> bool:
        return self.text.startswith("#")


def _read_tokens(text: str) -> Iterator[_Token]:
    """Yield what has to stay. The last token is an empty one, at the end."""
    starts = [0]
    for line in text.split("\n"):
        starts.append(starts[-1] + len(line) + 1)
    starts.append(starts[-1])
    position = begin = depth = level = 0
    is_start = True
    for token in tokenize.generate_tokens(io.StringIO(text).readline):
        name = tokenize.tok_name[token.type]
        if name in {"INDENT", "DEDENT"}:
            level += 1 if name == "INDENT" else -1
        elif name == "NEWLINE":
            is_start = True
        elif name not in {"NL", "ENDMARKER"}:
            depth += (name in STRING_STARTS) - (name in STRING_ENDS)
            if name not in STRING_ENDS and depth <= (name in STRING_STARTS):
                begin = starts[token.start[0] - 1] + token.start[1]
            if not depth:
                end = starts[token.end[0] - 1] + token.end[1]
                gap = text[position:begin]
                yield _Token(text[begin:end], gap, level if is_start else None)
                position = end
                # A comment in front of a statement doesn't start one.
                is_start = is_start and name == "COMMENT"
    yield _Token("", text[position:], 0)


def _write(text: str, *, spaces: bool, lines: bool) -> Iterator[str]:
    before = _Token("", "", None)
    for token in _read_tokens(text):
        above, line_break, indentation = token.gap.rpartition("\n")
        if spaces:
            indentation = " " * (token.level or 0)
        if not line_break:
            yield _shorten(before, token) if spaces else token.gap
        elif not lines:
            # This can hold a backslash, which has to stay.
            parts = above.split("\n")
            yield "\n".join(part.strip(BLANK) if spaces else part for part in parts)
            yield line_break + indentation
        elif token.level is None and not token.is_comment and not before.is_comment:
            yield _shorten(before, token)
        else:
            # Comments that were apart stay apart. Otherwise slimming again could take
            # one for a part of the other.
            is_apart = before.is_comment and token.is_comment and "\n" in above
            ending = "\r\n" if above.endswith("\r") else "\n"
            yield ending * (1 + is_apart) if before.text else ""
            yield indentation if token.text else ""
        yield token.text
        before = token


def _shorten(before: _Token, token: _Token) -> str:
    """Return a space if the two tokens would become another one without it."""
    last, first = before.text[-1:], token.text[:1]
    if token.is_comment:
        return " " if last else ""
    if first == ".":
        return " " if last.isdecimal() else ""
    return " " if _is_word(last) and _is_word(first) else ""


def _is_word(character: str) -> bool:
    return character == "_" or character.isalnum() or character > "\x7f"


def _line_numbers(tree: ast.Module) -> list[int]:
    return [node.lineno for node in ast.walk(tree) if isinstance(node, ast.stmt)]
