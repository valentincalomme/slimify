"""Remove parts of docstrings."""

import ast
import re
import warnings
from collections.abc import Callable, Container, Sequence

from slimify.settings import Docstrings

# The documentation lists the names in these three:
# https://valentincalomme.github.io/slimify/reference/recognized/#sections-of-docstrings
SECTIONS = (
    *("args", "arguments", "parameters", "params", "other parameters"),
    *("keyword args", "keyword arguments", "attributes", "return", "returns", "yield"),
    *("yields", "receives", "raises", "warns"),
)
FIELDS = (
    *("param", "parameter", "arg", "argument", "key", "keyword", "type", "return"),
    *("returns", "rtype", "raise", "raises", "except", "exception", "yield", "yields"),
    *("ytype", "var", "ivar", "cvar", "vartype"),
)
EXAMPLE_TITLES = ("example", "examples", "doctest", "doctests", "usage")
NAMES = "|".join(SECTIONS)
GOOGLE_SECTION = re.compile(rf"\s*({NAMES})\s*:\s*", re.IGNORECASE)
NUMPY_SECTION = re.compile(rf"\s*({NAMES})\s*", re.IGNORECASE)
UNDERLINE = re.compile(r"\s*-{3,}\s*")
SPHINX_FIELD = re.compile(rf"\s*:({'|'.join(FIELDS)})\b[^:]*:.*")
EXAMPLE_TITLE = re.compile(
    rf"\s*({'|'.join(EXAMPLE_TITLES)})\s*:{{0,2}}\s*", re.IGNORECASE
)
FENCE = re.compile(r"\s*(```|~~~).*")

FindEnd = Callable[[Sequence[str], int], int | None]


def trim_docstring(literal: str, parts: Container[str]) -> str:
    """Trim a docstring that is written as a string literal, quotes included.

    The literal is returned as it is when there is nothing to trim, or when trimming
    the source and trimming the string that it stands for don't agree.
    """
    # With other quotes, it is almost always a single line, and that stays anyway.
    quotes = re.match(r"[rRuU]?(\"\"\"|''')", literal)
    if quotes is None:
        return literal
    body = literal[quotes.end() : -3]
    trimmed = trim_text(body, parts)
    if trimmed == body:
        return literal
    result = f"{quotes[0]}{trimmed}{quotes[1]}"
    try:
        with warnings.catch_warnings():
            # Python warns about escapes such as "\d", which is not for our user.
            warnings.simplefilter("ignore")
            before, after = ast.literal_eval(literal), ast.literal_eval(result)
        if after != trim_text(before, parts):
            return literal
    except (SyntaxError, ValueError):
        return literal
    return result


def trim_text(text: str, parts: Container[str]) -> str:
    r"""Remove parts from the text of a docstring.

    >>> trim_text("Add numbers.\n\nArgs:\n    a: One.\n\nFast.", ["sections"])
    'Add numbers.\n\nFast.'
    """
    # What goes can bring lines together that look like another part. Trimming the
    # result has to change nothing, so go on until that is so.
    while (shorter := _trim_once(text, parts)) != text:
        text = shorter
    return text


def _trim_once(text: str, parts: Container[str]) -> str:
    lines = text.split("\n")
    if Docstrings.DETAILS in parts:
        lines = _first_paragraph(lines)
    if Docstrings.SECTIONS in parts:
        lines = _cut(lines, _section_end)
    if Docstrings.DOCTESTS in parts:
        # A title that never had an example under it is not ours to remove.
        shorter = _cut(lines, _doctest_end)
        if shorter != lines:
            lines = _cut(shorter, _empty_example_end)
    result = "\n".join(lines)
    return text if result == text else result.rstrip()


def _cut(lines: Sequence[str], find_end: FindEnd) -> list[str]:
    """Leave out every part that `find_end` recognises by its first line.

    It returns the line after the part, or None if no part starts there. The first
    line of a docstring is its summary, so it always stays.
    """
    kept = list(lines[:1])
    index = 1
    while index < len(lines):
        end = find_end(lines, index)
        if end is None:
            kept.append(lines[index])
            index += 1
        else:
            index = end
    return kept


def _first_paragraph(lines: Sequence[str]) -> list[str]:
    start = next((n for n, line in enumerate(lines) if line.strip()), len(lines))
    end = next((n for n in range(start, len(lines)) if not lines[n].strip()), None)
    if end is None or not any(line.strip() for line in lines[end:]):
        return list(lines)
    return list(lines[:end])


def _section_end(lines: Sequence[str], start: int) -> int | None:
    line = lines[start]
    if NUMPY_SECTION.fullmatch(line) and _is_underlined(lines, start):
        return next(
            (n for n in range(start + 2, len(lines)) if _is_underlined(lines, n)),
            len(lines),
        )

    is_field = SPHINX_FIELD.fullmatch(line) is not None
    if not is_field and not GOOGLE_SECTION.fullmatch(line):
        return None
    index = start + 1
    while index < len(lines) and (
        not lines[index].strip() or _indent(lines[index]) > _indent(line)
    ):
        index += 1
    has_content = any(entry.strip() for entry in lines[start + 1 : index])
    return index if is_field or has_content else None


def _doctest_end(lines: Sequence[str], start: int) -> int | None:
    """Find the end of an example, which is a blank line or the end of its block."""
    if not lines[start].lstrip().startswith(">>>"):
        return None
    index = start + 1
    while (
        index < len(lines)
        and lines[index].strip()
        and not FENCE.fullmatch(lines[index])
        and _indent(lines[index]) >= _indent(lines[start])
    ):
        index += 1
    # One blank line stays, the one before the example.
    if not lines[start - 1].strip():
        while index < len(lines) and not lines[index].strip():
            index += 1
    return index


def _empty_example_end(lines: Sequence[str], start: int) -> int | None:
    """Find a title or a fenced block that has nothing left in it."""
    line = lines[start]
    index = start + 1
    if FENCE.fullmatch(line) and line.strip().strip("`~"):
        while index < len(lines) and not lines[index].strip():
            index += 1
        closes = index < len(lines) and lines[index].strip() in {"```", "~~~"}
        return index + 1 if closes else None
    if not EXAMPLE_TITLE.fullmatch(line):
        return None
    if _is_underlined(lines, start):
        index += 1
    elif not line.rstrip().endswith(":"):
        return None
    while index < len(lines) and not lines[index].strip():
        index += 1
    is_empty = (
        index == len(lines)
        or _indent(lines[index]) < _indent(line)
        or _is_underlined(lines, index)
        or (_indent(lines[index]) == _indent(line) and line.rstrip().endswith(":"))
    )
    return index if is_empty else None


def _is_underlined(lines: Sequence[str], index: int) -> bool:
    return (
        bool(lines[index].strip())
        and index + 1 < len(lines)
        and UNDERLINE.fullmatch(lines[index + 1]) is not None
    )


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip())
