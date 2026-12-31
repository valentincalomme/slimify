"""Slim the source of a module, and remove its comments and docstrings.

Code is never regenerated. The exact characters to remove are cut from the source,
and every line keeps its number, so tracebacks still match the repository. Only `lines`
changes that, for those who ask.
"""

# Why it works like this, and not with ast.unparse:
# https://valentincalomme.github.io/slimify/contributing/decisions/#cut-characters-and-compare-the-program

import ast
import re
import warnings
from collections.abc import (
    Collection,
    Container,
    Iterable,
    Iterator,
    Mapping,
    MutableSequence,
    Sequence,
)
from dataclasses import replace
from fnmatch import fnmatchcase
from pathlib import PurePosixPath

from slimify._code import remove_code
from slimify._layout import compact
from slimify._module import (
    CannotSlimError,
    Documented,
    column_of,
    find_directives,
    is_string,
    licence_lines,
    read_module,
)
from slimify._references import parse
from slimify._target import ANYWHERE, Target
from slimify._trim import trim_docstring
from slimify.settings import Comments, Docstrings, Settings

CODING = re.compile(r"^[ \t\f]*#.*?coding[:=]")
LAST_CODING_LINE = 2  # Python ignores an encoding below it
TODO = re.compile(r"#[\s:!-]*(todo|fixme|xxx|hack)\b", re.IGNORECASE)
# A line that belongs to the TODO above it is indented further.
CONTINUATION = re.compile(r"#(\s{2,}|\t)\S")
TOOL = re.compile(
    r"#+[:!]?\s*("
    r"type:\s*ignore\b|noqa\b|nosec\b|nosemgrep\b|noinspection\b|pragma:|"
    r"(ruff|flake8|isort|yapf|fmt|black|pylint|pyright|pyre|mypy|ty|bandit|"
    r"coverage|cspell|codespell|autopep8|pyrefly|vulture|pytype)\s*:|"
    r"(pyre-(ignore|fixme|strict|unsafe)|cspell|spellchecker|codespell)\b|"
    r"(fmt|yapf):\s*(on|off|skip)\b)",
    re.IGNORECASE,
)
# Click and Typer show the docstrings of these functions as help.
COMMAND_DECORATORS = frozenset({"callback", "command", "group"})


def slim_source(
    source: bytes,
    settings: Settings,
    path: PurePosixPath = PurePosixPath(),
    needed: Container[int] = (),
    target: Target = ANYWHERE,
) -> bytes:
    """Return the source without the comments, docstrings and code that have to go.

    `path` is where the module is installed, which tells what kind of module it is.
    Docstrings that start on a line in `needed` stay. `target` is where the wheel can be
    installed, which tells what code can never run.

    Raises `CannotSlimError` if the result would not be the program it should be.

    >>> slim_source(b"x = 1  # one", Settings(comments=("all",)))
    b'x = 1'
    """
    module = read_module(source)
    lines, found = module.lines, module.comments
    directives = find_directives(lines, found)
    if "skip-file" in directives.values():
        return source

    settings = _follow_directives(settings, directives)
    try:
        # First, so that what follows sees the module as a second run would.
        source = remove_code(source, settings.code, target, path)
        module = read_module(source)
        lines, found = module.lines, module.comments
        _remove_comments(lines, found, settings.comments, kept=set(directives))
        if settings.docstrings:
            chosen = _choose_docstrings(module.tree, settings, path, directives)
            _edit_docstrings(lines, [c for c in chosen if c[1].lineno not in needed])
        result = "\n".join(lines).encode(module.encoding)
        # This makes a mistake in the steps above harmless, so nothing may skip it.
        if not is_same_program(source, result, docstrings=bool(settings.docstrings)):
            msg = "the result would not be the same program"
            raise CannotSlimError(msg)
        # Last, because this can move lines, and `needed` has their old numbers.
        return compact(result, settings.code)
    except RecursionError as error:
        # Python can parse more nested code than it can walk through afterwards.
        msg = f"it can't be read: {error}"
        raise CannotSlimError(msg) from error


def find_comments(source: bytes, kinds: Collection[str]) -> dict[int, str]:
    r"""Return the line and the text of each comment of these kinds.

    What someone chose to keep with a comment for slimify is left out. A licence notice
    is not in `all`, but a TODO next to it is, because slimming leaves that one behind.

    Raises `CannotSlimError` if the source can't be read, since nobody knows then.

    >>> find_comments(b"# Copyright Ada\n# TODO: ask Bob\nx = 1  # one", ["all"])
    {2: '# TODO: ask Bob', 3: '# one'}
    """
    module = read_module(source)
    lines, found = module.lines, module.comments
    directives = find_directives(lines, found)
    if not {"skip-file", "keep-comments"}.isdisjoint(directives.values()):
        return {}

    chosen: dict[int, int] = {}
    if Comments.ALL in kinds:
        licences = licence_lines(lines, found)
        chosen = {n: column for n, column in found if n not in licences}
        kinds = {*kinds, Comments.TODOS}
    for number, column in _choose_comments(lines, found, kinds):
        chosen.setdefault(number, column)
    return {
        number: lines[number - 1][column:].strip()
        for number, column in sorted(chosen.items())
        if number not in directives and not _is_for_python(number, lines[number - 1])
    }


def find_docstrings(
    source: bytes, settings: Settings, path: PurePosixPath
) -> dict[int, str]:
    r"""Return the line and the owner of each docstring that has to go.

    >>> source = b"class A:\n    def f():\n        'Doc.'"
    >>> find_docstrings(source, Settings(docstrings=("all",)), PurePosixPath("a.py"))
    {3: 'A.f'}
    """
    if not settings.docstrings:
        return {}
    try:
        module = read_module(source)
    except CannotSlimError:
        return {}
    directives = find_directives(module.lines, module.comments)
    settings = _follow_directives(settings, directives)
    names = _qualified_names(module.tree)
    chosen = _choose_docstrings(module.tree, settings, path, directives)
    return {
        docstring.lineno: names[node]
        for node, docstring, _ in sorted(chosen, key=lambda c: c[1].lineno)
    }


def split_source(source: bytes) -> tuple[bytes, bytes, bytes] | None:
    """Return the source, without comments, and without docstrings either.

    This is for measuring, so it takes every comment and docstring out, also the ones
    that slimming would keep. Returns None for source that can't be parsed.

    >>> split_source(b"'Doc.'; x = 1  # one")
    (b"'Doc.'; x = 1  # one", b"'Doc.'; x = 1", b'; x = 1')
    """
    try:
        module = read_module(source)
    except CannotSlimError:
        return None
    lines = module.lines
    for number, column in module.comments:
        lines[number - 1] = lines[number - 1][:column].rstrip()
    without_comments = "\n".join(lines).encode(module.encoding)
    docstrings = filter(None, map(_get_docstring, _documented_nodes(module.tree)))
    # The result is only measured, so nothing checks here that it is still a program.
    for node in sorted(docstrings, key=lambda node: -node.lineno):
        first, last = node.lineno - 1, (node.end_lineno or 0) - 1
        before = lines[first][: column_of(lines[first], node.col_offset)]
        after = lines[last][column_of(lines[last], node.end_col_offset or 0) :]
        lines[first : last + 1] = [before + after]
    return source, without_comments, "\n".join(lines).encode(module.encoding)


def is_same_program(before: bytes, after: bytes, *, docstrings: bool) -> bool:
    """Tell whether two sources have the same syntax tree, on the same lines.

    With `docstrings`, differences in those are ignored.
    """
    old, new = parse(before), parse(after)
    if old is None or new is None:
        return False
    if not docstrings:
        return ast.dump(old, include_attributes=True) == ast.dump(
            new, include_attributes=True
        )
    try:
        # Finds what the parser lets through, such as a late __future__ import.
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            compile(after, "<slimmed>", "exec", dont_inherit=True)
    except (SyntaxError, ValueError):
        return False
    for tree in (old, new):
        for node in _documented_nodes(tree):
            _drop_docstring(node)
    # Columns may differ: in `"Doc."; x = 1`, the last part moves to the left.
    return ast.dump(old) == ast.dump(new) and _line_numbers(old) == _line_numbers(new)


def _follow_directives(settings: Settings, directives: Mapping[int, str]) -> Settings:
    """Return the settings without what a comment in the module rules out."""
    if "keep-comments" in directives.values():
        settings = replace(settings, comments=())
    if "keep-docstrings" in directives.values():
        settings = replace(settings, docstrings=())
    if "keep-code" in directives.values():
        settings = replace(settings, code=())
    return settings


def _remove_comments(
    lines: MutableSequence[str],
    found: Collection[tuple[int, int]],
    comments: Collection[str],
    kept: Iterable[int],
) -> None:
    kept_lines = licence_lines(lines, found).union(kept)
    if Comments.ALL not in comments:
        found = _choose_comments(lines, found, comments)
    for number, column in found:
        line = lines[number - 1]
        if number in kept_lines or _is_for_python(number, line):
            continue
        ending = "\r" if line.endswith("\r") else ""
        lines[number - 1] = line[:column].rstrip() + ending


def _is_for_python(number: int, line: str) -> bool:
    """Tell whether this is the `#!` line or the encoding, which have a meaning."""
    return (number == 1 and line.startswith("#!")) or (
        number <= LAST_CODING_LINE and CODING.match(line) is not None
    )


def _choose_comments(
    lines: Sequence[str], found: Iterable[tuple[int, int]], comments: Collection[str]
) -> list[tuple[int, int]]:
    """Return the line and column from which each of these comments has to go."""
    patterns = [pattern for pattern in comments if pattern.startswith("#")]
    chosen: list[tuple[int, int]] = []
    todo = None
    for number, column in found:
        text = lines[number - 1][column:].rstrip()
        # Only a comment on its own line can go on with the TODO above it.
        alone = not lines[number - 1][:column].strip()
        continues = todo == number - 1 and alone and CONTINUATION.match(text)
        is_todo = bool(TODO.match(text) or continues)
        if is_todo:
            todo = number
        if (is_todo and Comments.TODOS in comments) or any(
            fnmatchcase(text, pattern) for pattern in patterns
        ):
            chosen.append((number, column))
        elif Comments.DIRECTIVES in comments and (tool := TOOL.search(text)):
            # An explanation in front of the directive is for people, so it stays,
            # unless the user asked to remove what is then left.
            left = text[: tool.start()].rstrip()
            whole = any(fnmatchcase(left, pattern) for pattern in patterns)
            chosen.append((number, column if whole else column + tool.start()))
    return chosen


def _choose_docstrings(
    tree: ast.Module,
    settings: Settings,
    path: PurePosixPath,
    directives: Mapping[int, str],
) -> Iterator[tuple[Documented, ast.stmt, set[str]]]:
    """Yield each docstring that may change, with its owner and what has to go."""
    protected = {line for line, directive in directives.items() if directive == "keep"}
    scopes = _find_scopes(tree, path)
    uses_own_docstring = any(
        isinstance(node, ast.Name) and node.id == "__doc__" for node in ast.walk(tree)
    )
    for node in _documented_nodes(tree):
        docstring = _get_docstring(node)
        # A program often prints its own docstring as its help.
        if docstring is None or (isinstance(node, ast.Module) and uses_own_docstring):
            continue
        if not isinstance(node, ast.Module):
            header = range(node.lineno, docstring.lineno + 1)
            if _is_command(node) or not protected.isdisjoint(header):
                continue
        if protected & {docstring.lineno, docstring.end_lineno}:
            continue
        if parts := settings.docstring_parts(scopes[node]):
            yield node, docstring, parts


def _edit_docstrings(
    lines: MutableSequence[str],
    chosen: Iterable[tuple[Documented, ast.stmt, Container[str]]],
) -> None:
    # From the end, so that an edit doesn't move the ones that are still to come.
    for node, docstring, parts in sorted(chosen, key=lambda c: -c[1].lineno):
        _edit_docstring(lines, docstring, parts, can_be_cut=_can_be_cut(node))


def _edit_docstring(
    lines: MutableSequence[str],
    docstring: ast.stmt,
    parts: Container[str],
    *,
    can_be_cut: bool,
) -> None:
    first, last = docstring.lineno - 1, (docstring.end_lineno or 0) - 1
    crlf = lines[first].endswith("\r")
    block = "\n".join(line.removesuffix("\r") for line in lines[first : last + 1])
    start = column_of(lines[first], docstring.col_offset)
    tail = lines[last].removesuffix("\r")
    after = tail[column_of(tail, docstring.end_col_offset or 0) :]
    before, literal = block[:start], block[start : len(block) - len(after)]

    # Nothing else than a comment may follow, or the next statement would move.
    alone = not after.strip() or after.lstrip().startswith("#")
    if Docstrings.ALL not in parts:
        replacement = trim_docstring(literal, parts) if alone else literal
    elif alone and can_be_cut and not before.strip():
        replacement, after = "", after.lstrip()
    else:
        replacement = "pass" if alone or first == last else literal
    if replacement == literal:
        return

    # Empty lines take the place of what is gone, so that the lines below don't move.
    new = f"{before}{replacement}{after}".rstrip().split("\n")
    new += [""] * (last - first + 1 - len(new))
    lines[first : last + 1] = [line + "\r" for line in new] if crlf else new


def _documented_nodes(tree: ast.Module) -> Iterator[Documented]:
    for node in ast.walk(tree):
        if isinstance(node, Documented):
            yield node


def _find_scopes(tree: ast.Module, path: PurePosixPath) -> dict[ast.AST, set[str]]:
    """Return for each item with a docstring what kind it is, and who can see it."""
    scopes: dict[ast.AST, set[str]] = {}

    def add(node: ast.AST, kind: str, *, private: bool) -> None:
        access = "private" if private else "public"
        scopes[node] = {kind, access, f"{access}-{kind}"}

    def visit(node: ast.AST, *, parent: ast.AST, hidden: bool) -> None:
        for child in ast.iter_child_nodes(node):
            if not isinstance(
                child, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef
            ):
                visit(child, parent=parent, hidden=hidden)
                continue
            private = hidden or _is_private(child.name)
            is_class = isinstance(child, ast.ClassDef)
            is_method = not is_class and isinstance(parent, ast.ClassDef)
            kind = "classes" if is_class else "methods" if is_method else "functions"
            add(child, kind, private=private)
            if is_method and _is_magic(child.name):
                scopes[child] |= {"magic", "magic-methods"}
            # What is inside a function can't be reached from outside.
            visit(child, parent=child, hidden=private or not is_class)

    names = (*path.parts[:-1], path.stem)
    add(tree, "modules", private=any(map(_is_private, names)))
    if names[-1:] == ("__init__",):
        scopes[tree].add("init-modules")
    visit(tree, parent=tree, hidden=False)
    return scopes


def _qualified_names(tree: ast.Module) -> dict[ast.AST, str]:
    names: dict[ast.AST, str] = {tree: "the module"}

    def visit(node: ast.AST, prefix: str) -> None:
        for child in ast.iter_child_nodes(node):
            inner = prefix
            if isinstance(child, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
                names[child] = f"{prefix}{child.name}"
                inner = f"{names[child]}."
            visit(child, inner)

    visit(tree, "")
    return names


def _is_magic(name: str) -> bool:
    return name.startswith("__") and name.endswith("__")


def _is_private(name: str) -> bool:
    return name.startswith("_") and not _is_magic(name)


def _get_docstring(node: Documented) -> ast.stmt | None:
    return node.body[0] if node.body and is_string(node.body[0]) else None


def _can_be_cut(node: Documented) -> bool:
    """Tell whether the docstring can go without leaving `pass` in its place.

    A second string would become the new docstring, and a function needs a body.
    """
    if len(node.body) == 1:
        return isinstance(node, ast.Module)
    return not is_string(node.body[1])


def _is_command(node: ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    for decorator in node.decorator_list:
        target = decorator.func if isinstance(decorator, ast.Call) else decorator
        name = target.attr if isinstance(target, ast.Attribute) else None
        name = target.id if isinstance(target, ast.Name) else name
        if name in COMMAND_DECORATORS:
            return True
    return False


def _drop_docstring(node: Documented) -> None:
    if _get_docstring(node):
        del node.body[0]
    # In the slimmed source, `pass` can be where the docstring was.
    while node.body and isinstance(node.body[0], ast.Pass):
        del node.body[0]


def _line_numbers(tree: ast.Module) -> list[int]:
    return [node.lineno for node in ast.walk(tree) if isinstance(node, ast.stmt)]
