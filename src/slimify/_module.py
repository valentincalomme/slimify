"""Read the source of a module, and find the comments that always stay in it."""

import ast
import io
import re
import tokenize
from collections.abc import Collection, Iterable, Iterator, Sequence
from dataclasses import dataclass

from slimify._references import parse

# This also finds comments that only mention a licence. Those stay too, because a notice
# that is gone by mistake is worse than a comment that is left.
LICENCE = re.compile(r"copyright|licen[cs]e|spdx-|\(c\)\s*\d{4}|©", re.IGNORECASE)
# Slimming leaves the whole line with one of these alone. Without it, a second run would
# not know what to keep, and remove more than the first.
DIRECTIVE = re.compile(
    r"(?:^|\s)#\s*slimify:\s*(keep-code|keep-comments|keep-docstrings|keep|skip-file)(?![\w-])"
)
# Where a piece of code starts and ends
POSITION = ("lineno", "col_offset", "end_lineno", "end_col_offset")


class CannotSlimError(Exception):
    """The source can't be changed safely, so it has to stay as it is."""


@dataclass(frozen=True)
class Module:
    """What the functions below need to know of a module."""

    tree: ast.Module
    encoding: str
    lines: list[str]
    """Not a tuple, because this is what slimming edits."""
    comments: Sequence[tuple[int, int]]
    """The line, counted from 1, and column where each comment starts."""


def read_module(source: bytes) -> Module:
    """Read a module, or raise `CannotSlimError` with the reason why that fails."""
    tree = parse(source)
    if tree is None:
        msg = "this Python version can't parse it"
        raise CannotSlimError(msg)
    try:
        encoding, _ = tokenize.detect_encoding(io.BytesIO(source).readline)
        text = source.decode(encoding)
        comments = tuple(_find_comments(text))
    except (SyntaxError, tokenize.TokenError, UnicodeError, RecursionError) as error:
        msg = f"it can't be read: {error}"
        raise CannotSlimError(msg) from error
    # Python ends a line there, and the split below doesn't, so the numbers of lines
    # would not match.
    if "\r" in text.replace("\r\n", "\n"):
        msg = "it has old Mac line endings"
        raise CannotSlimError(msg)
    return Module(tree, encoding, text.split("\n"), comments)


def _find_comments(text: str) -> Iterator[tuple[int, int]]:
    """Yield the line, counted from 1, and column where each comment starts."""
    for token in tokenize.generate_tokens(io.StringIO(text).readline):
        if token.type == tokenize.COMMENT:
            yield token.start


def find_directives(
    lines: Sequence[str], found: Iterable[tuple[int, int]]
) -> dict[int, str]:
    """Return the lines with a comment for slimify, and what it asks for."""
    return {
        line: match[1]
        for line, column in found
        if (match := DIRECTIVE.search(lines[line - 1][column:]))
    }


def licence_lines(lines: Sequence[str], found: Collection[tuple[int, int]]) -> set[int]:
    """Return the lines of comments that hold a licence or copyright notice.

    A notice at the top of a file often has several paragraphs, so everything up to
    the first line of code belongs to it.
    """
    alone = {n for n, column in found if not lines[n - 1][:column].strip()}
    blocks: list[list[int]] = []
    for number, _ in found:
        follows = blocks and blocks[-1][-1] == number - 1
        if follows and {number, number - 1} <= alone:
            blocks[-1].append(number)
        else:
            blocks.append([number])

    header = []
    for number, line in enumerate(lines, 1):
        if number in alone:
            header.append(number)
        elif line.strip():
            break
    blocks.append(header)
    return {
        number
        for block in blocks
        if LICENCE.search("\n".join(lines[n - 1] for n in block))
        for number in block
    }


def column_of(line: str, offset: int) -> int:
    """Turn the offset that `ast` gives, in UTF-8 bytes, into one in characters."""
    return len(line.encode()[:offset].decode())


def is_string(node: ast.stmt) -> bool:
    return (
        isinstance(node, ast.Expr)
        and isinstance(node.value, ast.Constant)
        and isinstance(node.value.value, str)
    )


def is_same_tree(
    before: ast.AST, after: ast.AST, *, positions: bool = False, lines: bool = False
) -> bool:
    """Tell whether two syntax trees are equal, down to the type of each value.

    With `positions`, every piece of code also has to be in the same place. With
    `lines`, only every statement has to be on the same line.
    """
    # Does the same as comparing the text of `ast.dump`, but making that text takes
    # longer than everything else that is done with a module.
    queue: list[tuple[object, object]] = [(before, after)]
    while queue:
        old, new = queue.pop()
        # Python reuses many values, such as names.
        if old is new:
            continue
        kind = type(old)
        if kind is not type(new):
            return False
        if isinstance(old, ast.AST):
            names = old._fields
            if positions:
                names += POSITION
            elif lines and isinstance(old, ast.stmt):
                names += ("lineno",)
            queue += [(getattr(old, n, None), getattr(new, n, None)) for n in names]
        elif isinstance(old, list) and isinstance(new, list):
            if len(old) != len(new):
                return False
            queue += zip(old, new, strict=True)
        # The text also tells 0.0 and -0.0 apart.
        elif old != new or repr(old) != repr(new):
            return False
    return True
