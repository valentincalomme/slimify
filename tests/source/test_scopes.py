"""Tests for choosing docstrings by what they describe."""

import ast
from pathlib import PurePosixPath

import pytest

from slimify._source import find_docstrings
from slimify.settings import SCOPES as SETTINGS_SCOPES
from slimify.settings import Settings
from tests.source.helpers import slim

SCOPES = '''\
"""Module."""
def run():
    """Public."""
    def inner():
        """Local."""
        return 1
    return inner
def _helper():
    """Private."""
    return 1
class Tool:
    """Public class."""
    def __init__(self):
        """Public init."""
        self.x = 1
    def _reset(self):
        """Private method."""
        return 1
    def go(self):
        """Public method."""
        return 1
class _Hidden:
    """Private class."""
    def run(self):
        """Method of a private class."""
        return 1
    def __len__(self):
        """Magic of a private class."""
        return 1
if x:
    def _late():
        """Private in a branch."""
        return 1
'''
MODULE = {"Module."}
CLASSES = {"Public class.", "Private class."}
METHODS = {"Public init.", "Public method.", "Private method."}
METHODS |= {"Method of a private class.", "Magic of a private class."}
FUNCTIONS = {"Public.", "Local.", "Private.", "Private in a branch."}
ITEMS = CLASSES | METHODS | FUNCTIONS
PUBLIC = {"Public.", "Public class.", "Public init.", "Public method."}
MAGIC = {"Public init.", "Magic of a private class."}
GONE: dict[str, set[str]] = {
    "modules": MODULE,
    "classes": CLASSES,
    "functions": FUNCTIONS,
    "methods": METHODS,
    "public": PUBLIC | MODULE,
    "private": ITEMS - PUBLIC,
    "magic": MAGIC,
    "magic-methods": MAGIC,
    "public-modules": MODULE,
    "private-modules": set(),
    "init-modules": set(),
    "public-classes": {"Public class."},
    "private-classes": {"Private class."},
    "public-functions": {"Public."},
    "private-functions": FUNCTIONS - PUBLIC,
    "public-methods": {"Public init.", "Public method."},
    "private-methods": METHODS - PUBLIC,
}
SCOPES_OF_PATHS = {
    "demo/core.py": {"modules", "public", "public-modules"},
    "demo/__main__.py": {"modules", "public", "public-modules"},
    "demo/_core.py": {"modules", "private", "private-modules"},
    "demo/_vendor/x.py": {"modules", "private", "private-modules"},
    "demo/__init__.py": {"modules", "public", "public-modules", "init-modules"},
    "demo/_vendor/__init__.py": {
        "modules",
        "private",
        "private-modules",
        "init-modules",
    },
}


def docstrings_in(source: str) -> set[str]:
    """Return every docstring."""
    nodes = (ast.Module, ast.ClassDef, ast.FunctionDef)
    found = {
        ast.get_docstring(node)
        for node in ast.walk(ast.parse(source))
        if isinstance(node, nodes)
    }
    return {text for text in found if text}


class TestDocstringScopes:
    """Scopes choose docstrings by what they describe, and where that is."""

    @pytest.mark.parametrize("scope", GONE)
    def test_takes_only_the_docstrings_in_the_scope(self, scope: str) -> None:
        """Every other docstring stays."""
        result = slim(SCOPES, docstrings=(f"{scope}:all",))
        assert docstrings_in(SCOPES) - docstrings_in(result) == GONE[scope]

    def test_every_scope_and_docstring_has_an_example(
        self, subtests: pytest.Subtests
    ) -> None:
        """Otherwise, the test above would leave something out."""
        with subtests.test("scopes"):
            assert GONE.keys() == set(SETTINGS_SCOPES)
        with subtests.test("docstrings"):
            assert docstrings_in(SCOPES) == ITEMS | MODULE

    @pytest.mark.parametrize("path", SCOPES_OF_PATHS)
    def test_path_decides_the_scopes_of_a_module(
        self, path: str, subtests: pytest.Subtests
    ) -> None:
        """A private folder makes all modules in it private."""
        for scope in SETTINGS_SCOPES:
            result = slim(SCOPES, docstrings=(f"{scope}:all",), path=path)
            is_gone = "Module." not in docstrings_in(result)
            with subtests.test(scope):
                assert is_gone == (scope in SCOPES_OF_PATHS[path]), (
                    f"the docstring of {path} was {'removed' if is_gone else 'kept'}"
                )

    def test_public_code_in_a_private_module_is_public(self) -> None:
        """What is in a module goes by its own name, since others can import it."""
        result = slim(SCOPES, docstrings=("private:all",), path="demo/_core.py")
        assert docstrings_in(result) == PUBLIC

    def test_scopes_add_up(self, subtests: pytest.Subtests) -> None:
        """A docstring loses the parts of every scope that it is in."""
        source = (
            'def _f():\n    """Do.\n\n    Args:\n        a: b\n\n'
            '    >>> 1\n    1\n\n    More."""\n'
        )
        with subtests.test("two scopes that it is in"):
            both = slim(source, docstrings=("sections", "private:doctests"))
            assert both.rstrip() == 'def _f():\n    """Do.\n\n    More."""'
        with subtests.test("two scopes that it is not in"):
            assert slim(source, docstrings=("public:all", "magic:all")) == source

    def test_names_the_owner_of_each_docstring(self) -> None:
        """Reports name what a person would look for, also in another encoding."""
        source = b"""# coding: latin-1
'\xe9'
class A:
    if x:
        def f():
            'Doc.'
            class B: 'Doc.'
def g():  # slimify: keep
    'Doc.'
"""
        everything = Settings(docstrings=("all",))
        path = PurePosixPath("a.py")
        assert find_docstrings(source, everything, path) == {
            2: "the module",
            6: "A.f",
            7: "A.f.B",
        }

    @pytest.mark.parametrize(
        ("source", "docstrings"),
        [
            pytest.param(b"print 'x'", ("all",), id="code that can't be parsed"),
            pytest.param(b"'Doc.'", (), id="docstrings that have to stay"),
        ],
    )
    def test_finds_nothing_that_can_not_go(
        self, source: bytes, docstrings: tuple[str, ...]
    ) -> None:
        """What slimming leaves alone is not listed either."""
        settings = Settings(docstrings=docstrings)
        assert find_docstrings(source, settings, PurePosixPath("a.py")) == {}
