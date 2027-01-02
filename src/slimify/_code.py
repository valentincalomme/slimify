"""Remove statements and type hints from the source of a module.

This changes the program on purpose. So each change is made twice, in the text and in
the syntax tree, and the two results have to match.
"""

import ast
import bisect
import io
import re
import tokenize
import warnings
from collections.abc import Collection, Container, MutableSequence
from pathlib import PurePosixPath
from types import UnionType

from slimify._comments import licence_lines
from slimify._module import (
    CannotSlimError,
    Module,
    column_of,
    find_directives,
    is_same_tree,
    is_string,
    read_module,
)
from slimify._references import Documented, parse
from slimify._rules import TEST_DIRECTORIES, is_test_filename
from slimify._target import Conditions, Target
from slimify.settings import NONE, Code

# Loggers have these names by convention, also when they are an attribute.
LOGGER = re.compile(r"_*(\w+_)?(log|logger|logging)", re.IGNORECASE)
# Calls in a debug message that can go with it, because all they do is make a value.
HARMLESS_CALLS = frozenset(
    {
        *("ascii", "bool", "dict", "float", "format", "hex", "id", "int"),
        *("isinstance", "len", "list", "max", "min", "repr", "round", "set"),
        *("sorted", "str", "sum", "tuple", "type"),
    }
)
HARMLESS_METHODS = frozenset({"format", "join"})
# Other decorators may read the hints of the function, as those of Typer, FastAPI and
# functools.singledispatch do.
HARMLESS_DECORATORS = frozenset(
    {
        *("abstractmethod", "asynccontextmanager", "cache", "cached_property"),
        *("classmethod", "contextmanager", "deleter", "final", "getter", "lru_cache"),
        *("overload", "override", "property", "setter", "staticmethod", "wraps"),
    }
)
# Asserts in here are what the code is for.
TESTING_DIRECTORIES = TEST_DIRECTORIES | {"testing"}

# These do something to the function around them, even in code that never runs.
Scoped = ast.Yield | ast.YieldFrom | ast.Global | ast.Nonlocal
# These do something when they run, besides giving a value.
Effect = Scoped | ast.NamedExpr | ast.Await
Function = ast.FunctionDef | ast.AsyncFunctionDef
Scope = Function | ast.Lambda | ast.ClassDef

# Where a statement can hold other ones
BLOCKS = ("body", "orelse", "finalbody")
LINE_END = re.compile(r"\r?\n")


AUTOMATIC = frozenset({Code.OTHER_VERSIONS, Code.OTHER_SYSTEMS})
"""What goes without a setting, if the name of a wheel says where it runs."""


def choose_kinds(code: Collection[str], target: Target) -> tuple[str, ...]:
    """Return the setting `code` with the kinds that are automatic for this wheel.

    `Requires-Python` doesn't count for that, because almost every wheel has it.

    >>> from slimify._target import find_target
    >>> choose_kinds(["spaces"], find_target("demo-1.0-py3-none-win_amd64.whl", ""))
    ('spaces', 'other-systems')
    """
    if NONE in code:
        return tuple(code)
    automatic = {
        Code.OTHER_VERSIONS: target.names_version,
        Code.OTHER_SYSTEMS: bool(target.systems),
    }
    added = [str(kind) for kind, is_known in automatic.items() if is_known]
    return (*code, *(kind for kind in added if kind not in code))


def remove_code(
    source: bytes,
    kinds: Collection[str],
    target: Target,
    path: PurePosixPath = PurePosixPath(),
) -> bytes:
    r"""Return the source without these kinds of `Code`, but with the same lines.

    Raises `CannotSlimError` if that can't be done safely.

    >>> from slimify._target import ANYWHERE
    >>> remove_code(b"def f(x):\n    assert x\n    return x", ["asserts"], ANYWHERE)
    b'def f(x):\n\n    return x'
    """
    if set(kinds) <= {Code.SPACES, Code.LINES}:
        return source
    module = read_module(source)
    directives = find_directives(module.lines, module.comments)
    protected = licence_lines(module.lines, module.comments).union(directives)
    remover = _Remover(module, set(kinds), target, path, protected)
    remover.visit_block(module.tree, module.tree.body)
    if not remover.edits:
        return source
    result = remover.apply().encode(module.encoding)
    # This makes a mistake in the steps above harmless, so nothing may skip it.
    if not _is_expected(module.tree, result):
        msg = "the result would not be the expected program"
        raise CannotSlimError(msg)
    return result


class _Remover:
    """Goes through a module once, and collects the edits of its text.

    The syntax tree changes along the way, into that of the program to expect.
    """

    def __init__(
        self,
        module: Module,
        kinds: Container[str],
        target: Target,
        path: PurePosixPath,
        protected: Collection[int],
    ) -> None:
        self.lines = tuple(module.lines)
        self.text = "\n".join(module.lines)
        self.starts = [0]
        for line in module.lines:
            self.starts.append(self.starts[-1] + len(line) + 1)
        self.tokens = [
            (self.starts[token.start[0] - 1] + token.start[1], token.string)
            for token in tokenize.generate_tokens(io.StringIO(self.text).readline)
            if token.string in {"else", ":", "->", "="}
        ]
        self.kinds = kinds
        self.conditions = Conditions(
            module.tree,
            target,
            versions=Code.OTHER_VERSIONS in kinds,
            systems=Code.OTHER_SYSTEMS in kinds,
            type_checking=Code.FOR_TYPE_CHECKERS in kinds,
        )
        self.protected = protected
        self.is_test = is_test_filename(path) or not TESTING_DIRECTORIES.isdisjoint(
            {*path.parts, path.stem}
        )
        self.function: Function | None = None
        """The function around the statement, unless a class is closer."""
        self.edits: list[tuple[int, int, str]] = []

    def apply(self) -> str:
        """Return the text with all edits."""
        parts, position = [], 0
        for start, end, replacement in sorted(self.edits):
            parts += [self.text[position:start], replacement]
            position = end
        return "".join([*parts, self.text[position:]])

    def visit_block(self, owner: ast.AST, block: MutableSequence[ast.stmt]) -> None:
        """Remove what has to go from a list of statements, and from what is in them."""
        left: list[ast.stmt] = []
        removed: list[ast.stmt] = []
        for statement in block:
            new = self._visit(statement)
            left += new
            if not new:
                removed.append(statement)
        # Otherwise the string that comes first now would become the docstring.
        hides_string = (
            isinstance(owner, Documented)
            and removed[:1] == block[:1]
            and bool(left)
            and is_string(left[0])
        )
        needs_pass = hides_string or (not left and not isinstance(owner, ast.Module))
        for statement in removed:
            self._remove(statement, "pass" if needs_pass else "")
            needs_pass = False
        block[:] = [ast.Pass(), *left] if hides_string else left

    def _visit(self, statement: ast.stmt) -> list[ast.stmt]:
        """Return what is left of a statement, which is nothing if it has to go."""
        if self._is_unwanted(statement) and self._may_go(statement):
            return []
        match statement:
            case ast.If():
                return self._visit_if(statement)
            case ast.AnnAssign() if Code.LOCAL_HINTS in self.kinds and self.function:
                return self._without_hint(statement, self.function)
            case ast.FunctionDef() | ast.AsyncFunctionDef() | ast.ClassDef():
                self._visit_definition(statement)
            case _:
                # The branches of `try` and `match` have statements of their own.
                parts = [
                    part
                    for part in ast.iter_child_nodes(statement)
                    if isinstance(part, ast.ExceptHandler | ast.match_case)
                ]
                for part in [statement, *parts]:
                    for name in BLOCKS:
                        if block := getattr(part, name, None):
                            self.visit_block(part, block)
        return [statement]

    def _is_unwanted(self, statement: ast.stmt) -> bool:
        match statement:
            case ast.Assert():
                return Code.ASSERTS in self.kinds and not self.is_test
            case ast.Expr(value=ast.Call() as call):
                return Code.DEBUG_LOGS in self.kinds and _is_debug_log(call)
            case _:
                return False

    def _visit_definition(self, node: Function | ast.ClassDef) -> None:
        outer = self.function
        self.function = None if isinstance(node, ast.ClassDef) else node
        if self.function and Code.FUNCTION_HINTS in self.kinds:
            self._remove_function_hints(self.function)
        self.visit_block(node, node.body)
        self.function = outer

    def _visit_if(self, node: ast.If, *, is_elif: bool = False) -> list[ast.stmt]:
        """Remove the branches that never run. Those that are left stay in place."""
        value = self._evaluate(node)
        if value is False:
            return self._without_body(node, is_elif=is_elif)
        if value and node.orelse:
            self._cut_lines(self._else_line(node), node.end_lineno or 0)
            node.orelse = []
        self.visit_block(node, node.body)
        if following := self._elif(node):
            node.orelse = self._visit_if(following, is_elif=True)
        elif node.orelse:
            self.visit_block(node, node.orelse)
        return [node]

    def _without_body(self, node: ast.If, *, is_elif: bool) -> list[ast.stmt]:
        """Remove the first branch, and let the next one take its place."""
        first = node.lineno
        # Several in a row that never run go together.
        while (following := self._elif(node)) and self._evaluate(following) is False:
            node = following
        if not node.orelse:
            if is_elif:
                self._cut_lines(first, node.end_lineno or 0)
            return []
        line = self._else_line(node)
        self._cut_lines(first, line - 1)
        if is_elif:
            if following:
                return self._visit_if(following, is_elif=True)
            self.visit_block(node, node.orelse)
            return node.orelse
        start = self.starts[line - 1] + _indentation(self.lines[line - 1])
        if following:
            self.edits.append((start, start + len("elif"), "if"))
            return self._visit_if(following)
        # This keeps the lines below as they are, where `if True` would be longer.
        self.edits.append((start, start + len("else"), "if 1"))
        new = ast.If(ast.Constant(1), node.orelse, [], lineno=line, col_offset=0)
        self.visit_block(new, new.body)
        return [new]

    def _evaluate(self, node: ast.If) -> bool | None:
        """Return what the condition always is, unless what never runs has to stay."""
        value = self.conditions.evaluate(node.test)
        if value is None or (value and not node.orelse):
            return value
        first, last = node.lineno, node.end_lineno or 0
        if value:
            first = self._else_line(node)
        elif node.orelse:
            last = self._else_line(node) - 1
        dead = node.orelse if value else node.body
        scoped = any(isinstance(n, Scoped) for part in dead for n in ast.walk(part))
        return None if scoped or self._is_protected(first, last) else value

    def _elif(self, node: ast.If) -> ast.If | None:
        """Return the `elif` below, which is an `if` in the `else` for Python."""
        match node.orelse:
            case [ast.If() as following]:
                line = self.lines[following.lineno - 1]
                return (
                    following if line[_indentation(line) :].startswith("elif") else None
                )
            case _:
                return None

    def _else_line(self, node: ast.If) -> int:
        """Return the line where the part starts for when the condition is false."""
        if following := self._elif(node):
            return following.lineno
        return bisect.bisect(self.starts, self._find("else", self._end(node.body[-1])))

    def _without_hint(self, node: ast.AnnAssign, function: Function) -> list[ast.stmt]:
        """Turn `x: int = 1` into `x = 1`, and remove a hint without a value."""
        if not self._may_go(node, apart_from=node.value):
            return [node]
        if node.value is None:
            # It also says that the name is local, so something else has to say so too.
            needed = not isinstance(node.target, ast.Name | ast.Attribute) or (
                isinstance(node.target, ast.Name)
                and node.target.id not in _find_locals(function)
            )
            return [node] if needed else []
        start = self._find(":", self._end(node.target))
        end = self._find("=", self._end(node.annotation))
        self._cut(self._skip_back(start), end, " ", glue=" \\")
        new = ast.Assign([node.target], node.value)
        return [ast.copy_location(new, node)]

    def _remove_function_hints(self, node: Function) -> None:
        if not all(map(_is_harmless, node.decorator_list)) or self._is_protected(
            node.lineno, max(node.lineno, node.body[0].lineno - 1)
        ):
            return
        arguments = node.args
        for argument in [
            *(*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs),
            *filter(None, (arguments.vararg, arguments.kwarg)),
        ]:
            if argument.annotation and not _has(argument.annotation, Effect):
                start = self._find(":", self._offset(argument))
                self._cut(self._skip_back(start), self._end(argument))
                argument.annotation = None
        if node.returns and not _has(node.returns, Effect):
            before = bisect.bisect(self.tokens, (self._offset(node.returns), ""))
            start = next(p for p, text in self.tokens[before - 1 :: -1] if text == "->")
            end = self._find(":", self._end(node.returns))
            # A line can't end here, unless the next one is told to go on with it.
            self._cut(self._skip_back(start), end, glue=" \\")
            node.returns = None

    def _may_go(self, node: ast.stmt, apart_from: ast.expr | None = None) -> bool:
        parts = [part for part in ast.iter_child_nodes(node) if part is not apart_from]
        return not any(_has(part, Effect) for part in parts) and not (
            self._is_protected(node.lineno, node.end_lineno or 0)
        )

    def _is_protected(self, first: int, last: int) -> bool:
        """Tell whether a licence or a comment for slimify is on these lines."""
        return any(first <= line <= last for line in self.protected)

    def _remove(self, node: ast.stmt, replacement: str) -> None:
        start, end = self._offset(node), self._end(node)
        first, last = self.starts[node.lineno - 1], self._line_end(node.end_lineno or 0)
        # With another statement on the same line, only this one goes.
        if self.text[first:start].strip() or not re.fullmatch(
            r"[\s;]*(#.*)?", self.text[end:last]
        ):
            self._cut(start, end, "pass", glue=" \\")
        else:
            indentation = self.text[first:start] if replacement else ""
            self._cut(first, last, indentation + replacement)

    def _cut_lines(self, first: int, last: int) -> None:
        self._cut(self.starts[first - 1], self._line_end(last))

    def _cut(self, start: int, end: int, replacement: str = "", glue: str = "") -> None:
        """Replace a part of the text, and keep the number of lines the same."""
        ends = LINE_END.findall(self.text, start, end)
        new = replacement + "".join(glue + line_end for line_end in ends)
        self.edits.append((start, end, new))

    def _find(self, text: str, position: int) -> int:
        """Return where the first of these tokens is from a position on."""
        after = bisect.bisect_left(self.tokens, (position, ""))
        return next(p for p, found in self.tokens[after:] if found == text)

    def _skip_back(self, position: int) -> int:
        return len(self.text[:position].rstrip(" \t"))

    def _line_end(self, line: int) -> int:
        return self.starts[line - 1] + len(self.lines[line - 1].removesuffix("\r"))

    def _offset(self, node: ast.stmt | ast.expr | ast.arg) -> int:
        line = node.lineno - 1
        return self.starts[line] + column_of(self.lines[line], node.col_offset)

    def _end(self, node: ast.stmt | ast.expr | ast.arg) -> int:
        line = (node.end_lineno or 0) - 1
        return self.starts[line] + column_of(self.lines[line], node.end_col_offset or 0)


def _indentation(line: str) -> int:
    return len(line) - len(line.lstrip())


def _has(node: ast.AST, kinds: type | UnionType) -> bool:
    return any(isinstance(part, kinds) for part in ast.walk(node))


def _is_debug_log(call: ast.Call) -> bool:
    """Tell whether this only logs a message with the level `DEBUG`."""
    match call.func:
        case ast.Attribute(
            value=ast.Name(id=name) | ast.Attribute(attr=name), attr="debug"
        ):
            pass
        case _:
            return False
    return LOGGER.fullmatch(name) is not None and all(
        _is_harmless_call(part)
        for part in ast.walk(call)
        if isinstance(part, ast.Call) and part is not call
    )


def _is_harmless_call(call: ast.Call) -> bool:
    match call.func:
        case ast.Name(id=name):
            return name in HARMLESS_CALLS
        # The method of any other object can do something, whatever its name.
        case ast.Attribute(value=ast.Constant(value=str()), attr=name):
            return name in HARMLESS_METHODS
        case _:
            return False


def _is_harmless(decorator: ast.expr) -> bool:
    target = decorator.func if isinstance(decorator, ast.Call) else decorator
    match target:
        case ast.Name(id=name) | ast.Attribute(attr=name):
            return name in HARMLESS_DECORATORS
        case _:
            return False


def _find_locals(function: Function) -> set[str]:
    """Return the names that a function gives a value."""
    arguments = function.args
    names = {
        argument.arg
        for argument in (
            *(*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs),
            *filter(None, (arguments.vararg, arguments.kwarg)),
        )
    }
    queue: list[ast.AST] = [*function.body]
    while queue:
        node = queue.pop()
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            names.add(node.id)
        elif not isinstance(node, Scope | ast.comprehension | ast.AnnAssign):
            queue += ast.iter_child_nodes(node)
        elif isinstance(node, ast.AnnAssign) and node.value:
            queue.append(node.target)
    return names


def _is_expected(expected: ast.Module, result: bytes) -> bool:
    """Tell whether the result is this program, with each statement on its line."""
    new = parse(result)
    if new is None:
        return False
    try:
        # Finds what the parser lets through, such as `nonlocal` for an unknown name.
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            compile(result, "<slimmed>", "exec", dont_inherit=True)
    except (SyntaxError, ValueError):
        return False
    for tree in (expected, new):
        _drop_pass(tree)
    # The only `pass` that is left was made by `_drop_pass`, and has no line in either.
    return is_same_tree(expected, new, lines=True)


def _drop_pass(tree: ast.Module) -> None:
    """Remove each `pass`, except for one that keeps a string from being a docstring."""
    for node in ast.walk(tree):
        for name in BLOCKS:
            block = getattr(node, name, None)
            if not isinstance(block, list) or not block:
                continue
            left = [part for part in block if not isinstance(part, ast.Pass)]
            if (
                isinstance(node, Documented)
                and isinstance(block[0], ast.Pass)
                and left
                and is_string(left[0])
            ):
                left.insert(0, ast.Pass())
            block[:] = left
