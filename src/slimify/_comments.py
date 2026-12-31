"""Choose which comments of a module go, and find the licence notices that stay.

Slimming and `slimify check` both ask `choose_comments`. So the check never refuses a
comment that slimming can't remove.
"""

import re
from collections.abc import Collection, Container, Iterable, Iterator, Sequence
from dataclasses import dataclass
from fnmatch import fnmatchcase

from slimify.settings import Comments

CODING = re.compile(r"^[ \t\f]*#.*?coding[:=]")
LAST_CODING_LINE = 2  # Python ignores an encoding below it

TODO = re.compile(r"#[\s:!-]*(todo|fixme|xxx|hack)\b", re.IGNORECASE)
# A line that belongs to the TODO above it is indented further.
CONTINUATION = re.compile(r"#(\s{2,}|\t)\S")
# The documentation lists the names in these two:
# https://valentincalomme.github.io/slimify/reference/recognized/#comments-for-tools
TOOLS = (
    *("ruff", "flake8", "isort", "yapf", "fmt", "black", "pylint", "pyright", "pyre"),
    *("mypy", "ty", "bandit", "coverage", "cspell", "codespell", "autopep8"),
    *("pyrefly", "vulture", "pytype"),
)
"""With a colon behind the name, as in `ruff: ignore`."""
MARKERS = (
    *("type: ignore", "noqa", "nosec", "nosemgrep", "noinspection", "pyre-ignore"),
    *("pyre-fixme", "pyre-strict", "pyre-unsafe", "cspell", "spellchecker"),
    "codespell",
)
"""Without anything behind them."""
_MARKERS = "|".join(MARKERS).replace(" ", r"\s*")
TOOL = re.compile(
    rf"#+[:!]?\s*(pragma:|({'|'.join(TOOLS)})\s*:|({_MARKERS})\b)", re.IGNORECASE
)
# Type checkers read these in the stubs of an installed package. `# type: int` is an old
# way to write a type hint, so in a stub it can be the only place that has the type.
CHECKER = re.compile(
    r"#+\s*(type:|(mypy|pyre|pyrefly|pyright|pytype|ty)\s*:|"
    r"pyre-(ignore|fixme|strict|unsafe)\b)"
)
NEXT_COMMENT = re.compile(r"(?<=\s)(?=#)")

# This also finds comments that only mention a licence. Those stay too, because a notice
# that is gone by mistake is worse than a comment that is left.
LICENCE = re.compile(r"copyright|licen[cs]e|spdx-|\(c\)\s*\d{4}|©", re.IGNORECASE)
# A TODO may mention a licence and still go, but not if it looks like the notice itself.
# Some notices start like one of them, such as `# Black: Copyright 2018`.
NOTICE = re.compile(
    r"(?i:copyright\s*(\(c\)|\d{4})|\(c\)\s*\d{4}|spdx-[\w-]+:|licen[cs]ed under)|"
    r"[Cc]opyright [A-Z]|©"
)


@dataclass(frozen=True)
class Cut:
    """What has to go from the comment on one line."""

    line: int
    """Counted from 1."""
    column: int
    """Everything from here goes."""
    replacement: str = ""
    """What takes its place."""


def choose_comments(
    lines: Sequence[str],
    found: Collection[tuple[int, int]],
    kinds: Collection[str],
    *,
    is_stub: bool = False,
) -> Iterator[Cut]:
    """Yield what has to go to remove these kinds of comments.

    A licence notice stays. A TODO or a comment for a tool next to it can go. In a type
    stub, comments for type checkers stay too.
    """
    todos = _todo_lines(lines, found)
    licences = _licence_lines(lines, found, todos)
    for number, column in found:
        line = lines[number - 1]
        if _is_for_python(number, line):
            continue
        text = line[column:].rstrip()
        start = _find_start(
            text,
            kinds,
            is_todo=number in todos,
            in_licence=number in licences,
            is_stub=is_stub,
        )
        if start is None:
            continue
        replacement = _for_type_checkers(text[start:]) if is_stub else ""
        if replacement == text[start:]:
            continue
        # An empty line would split the notice in two, and a second run would not know
        # that the part without the word "licence" belongs to it.
        if number in licences and not text[:start] and not replacement:
            replacement = "#"
        yield Cut(number, column + start, replacement)


def licence_lines(lines: Sequence[str], found: Collection[tuple[int, int]]) -> set[int]:
    """Return the lines of comments that hold a licence or copyright notice.

    A notice at the top of a file often has several paragraphs, so everything up to
    the first line of code belongs to it.
    """
    return _licence_lines(lines, found, _todo_lines(lines, found))


def _find_start(
    text: str,
    kinds: Collection[str],
    *,
    is_todo: bool,
    in_licence: bool,
    is_stub: bool,
) -> int | None:
    """Return from where a comment has to go, or None if all of it stays."""
    everything = Comments.ALL in kinds
    if everything and not in_licence:
        return 0
    if is_todo and (everything or Comments.TODOS in kinds):
        return 0
    # Nothing tells which lines of a notice matter, so a pattern can't choose them.
    patterns = [kind for kind in kinds if kind.startswith("#") and not in_licence]
    if _matches(text, patterns):
        return 0
    if everything or Comments.DIRECTIVES in kinds:
        start = _find_directive(text, is_stub=is_stub)
        # An explanation in front of the directive is for people, so it stays, unless
        # the user asked to remove what is then left.
        if start is not None and _matches(text[:start].rstrip(), patterns):
            return 0
        return start
    return None


def _matches(text: str, patterns: Iterable[str]) -> bool:
    return any(fnmatchcase(text, pattern) for pattern in patterns)


def _find_directive(text: str, *, is_stub: bool = False) -> int | None:
    """Return where the part of a comment that is for tools starts."""
    for tool in TOOL.finditer(text):
        if is_stub and CHECKER.match(text, tool.start()):
            continue
        return None if NOTICE.search(text, tool.start()) else tool.start()
    return None


def _for_type_checkers(text: str) -> str:
    """Return only the parts of a comment that type checkers read."""
    parts = NEXT_COMMENT.split(text)
    return "".join(part for part in parts if CHECKER.match(part)).rstrip()


def _is_for_python(number: int, line: str) -> bool:
    """Tell whether this is the `#!` line or the encoding, which have a meaning."""
    return (number == 1 and line.startswith("#!")) or (
        number <= LAST_CODING_LINE and CODING.match(line) is not None
    )


def _todo_lines(lines: Sequence[str], found: Iterable[tuple[int, int]]) -> set[int]:
    """Return the lines with a TODO, and those that go on with it."""
    todos: set[int] = set()
    indent = 0
    for number, column in found:
        text = lines[number - 1][column:].rstrip()
        if TODO.match(text):
            if not NOTICE.search(text):
                todos.add(number)
                indent = _indent(text)
        elif (
            number - 1 in todos
            # Only a comment on its own line can go on with the TODO above it.
            and not lines[number - 1][:column].strip()
            and CONTINUATION.match(text)
            # The rest of a notice can follow a TODO, with the same indentation.
            and _indent(text) > indent
            and not LICENCE.search(text)
        ):
            todos.add(number)
    return todos


def _indent(text: str) -> int:
    """Return how far the text of a comment is from its `#`."""
    text = text[1:].expandtabs()
    return len(text) - len(text.lstrip())


def _licence_lines(
    lines: Sequence[str], found: Collection[tuple[int, int]], todos: Container[int]
) -> set[int]:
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

    # What can go from a notice doesn't make something a notice. Otherwise a second run,
    # without the TODO about a licence, would remove the comments around it.
    texts: dict[int, str] = {}
    for number, column in found:
        text = "" if number in todos else lines[number - 1][column:]
        texts[number] = text[: _find_directive(text)]
    return {
        number
        for block in blocks
        if LICENCE.search("\n".join(texts[n] for n in block))
        for number in block
    }
