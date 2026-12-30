"""Examples for the pages about how slimify is built."""

from pathlib import Path

import pytest

from tests.usage.files import prepare


def test_rules() -> None:
    """The rules only see a path."""
    # --8<-- [start:rules]
    from pathlib import PurePosixPath

    from slimify._rules import Category, categorize

    siblings = frozenset({"greetings/core.py", "greetings/core.pyc"})

    path = PurePosixPath("greetings/tests/names.csv")
    assert categorize(path, siblings) is Category.TESTS

    # The module is there too, so the compiled copy can go.
    path = PurePosixPath("greetings/core.pyc")
    assert categorize(path, siblings) is Category.BYTECODE
    # --8<-- [end:rules]


def test_references() -> None:
    """The syntax tree tells what a module mentions."""
    # --8<-- [start:references]
    import ast

    from slimify._references import find_references

    source = """
    from .tests import helper
    template = open("docs/template.txt")
    """
    found = find_references(ast.parse(source.replace("    ", "")), "greetings")
    assert found.modules == {"greetings.tests", "greetings.tests.helper"}
    assert found.path_parts == {"docs", "template.txt"}
    # --8<-- [end:references]


def test_source() -> None:
    """Lines keep their number."""
    # --8<-- [start:source]
    from slimify._source import slim_source
    from slimify.settings import Settings

    source = b"""\
def greet(name):
    '''Greet someone.'''
    # Keep it short.
    return f"Hi {name}  # not a comment"
"""
    settings = Settings(comments=("all",), docstrings=("all",))
    assert (
        slim_source(source, settings)
        == b"""\
def greet(name):


    return f"Hi {name}  # not a comment"
"""
    )
    # --8<-- [end:source]


def test_needed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """What is needed can be passed on, and then it stays."""
    prepare(tmp_path)
    monkeypatch.chdir(tmp_path)
    # --8<-- [start:needed]
    from slimify.settings import Settings
    from slimify.slimming import Item, slim_wheel

    settings = Settings(docstrings=("all",))
    needed = [
        Item("greetings/tests/names.csv"),  # a file
        Item("greetings/core.py", line=17),  # the docstring that starts there
    ]
    report = slim_wheel("dist/greetings-1.0-py3-none-any.whl", None, settings, needed)
    assert "greetings/tests/names.csv" not in [file.path for file in report.removed]
    # --8<-- [end:needed]
    everything = slim_wheel(report.wheel, None, settings)
    assert everything.new_size < report.new_size
