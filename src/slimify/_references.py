"""Find out, with `ast`, what a module refers to."""

import ast
import re
import warnings
from dataclasses import dataclass, field

DOTTED_NAME = re.compile(r"[^\W\d]\w*(\.[^\W\d]\w*)+")
# A longer string is a text, and its words would make files look as if they are in use.
MAX_PATH_LENGTH = 200

Documented = ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef


@dataclass
class References:
    """What a module mentions."""

    modules: set[str] = field(default_factory=set)
    """Dotted names that are imported, or in a string such as "demo.tests.run"."""
    path_parts: set[str] = field(default_factory=set)
    """Words in strings that could be the name of a file or directory."""


def parse(source: bytes) -> ast.Module | None:
    """Parse a module, or return None if this Python version can't."""
    try:
        # Python warns about code that our user often didn't write, and can't change.
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return ast.parse(source)
    # Code that is nested too deeply ends in one of the last two.
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return None


def find_references(tree: ast.Module, package: str) -> References:
    """Collect the references in a module that belongs to `package`.

    >>> found = find_references(ast.parse("from .tests import helper"), "demo")
    >>> sorted(found.modules)
    ['demo.tests', 'demo.tests.helper']

    Docstrings don't count, because they are for people. If they did, a file could
    become unnecessary once slimify has removed the docstring that names it.
    """
    found = References()
    docstrings: set[ast.AST] = set()
    for node in ast.walk(tree):
        # `walk` goes from top to bottom, so it gets to the docstring itself later.
        if isinstance(node, Documented) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr):
                docstrings.add(first.value)
        match node:
            case ast.Import(names=names):
                found.modules.update(alias.name for alias in names)
            case ast.ImportFrom(module=module, names=names, level=level):
                base = _absolute(module or "", level, package)
                found.modules.add(base)
                found.modules.update(f"{base}.{alias.name}" for alias in names)
            case ast.Constant(value=str(text)) if (
                len(text) <= MAX_PATH_LENGTH and node not in docstrings
            ):
                found.path_parts.update(re.split(r"[/\\]", text))
                if DOTTED_NAME.fullmatch(text):
                    found.modules.add(text)
            case _:
                pass
    return found


def defines_tests(tree: ast.Module) -> bool:
    """Tell whether a module defines tests that pytest or unittest would collect.

    >>> defines_tests(ast.parse("def test_sum(): ..."))
    True
    """
    return any(
        (
            isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
            and node.name.startswith("test")
        )
        or (
            isinstance(node, ast.ClassDef)
            and (node.name.startswith("Test") or node.name.endswith(("Test", "Tests")))
        )
        for node in tree.body
    )


def _absolute(module: str, level: int, package: str) -> str:
    if level == 0:
        return module
    parents = package.split(".")
    parents = parents[: len(parents) - level + 1]
    return ".".join([*parents, module] if module else parents)
