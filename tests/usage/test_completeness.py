"""Tests that nothing is missing from the documentation, or left behind in it."""

import argparse
import re
import tomllib
from collections.abc import Iterator, Mapping

import pytest

from slimify._options import build_parser
from slimify.settings import KEYS
from tests.usage.test_examples import DOCS, HERE, ROOT


def commands() -> Mapping[str, argparse.ArgumentParser]:
    """Return the parser of each command."""
    [action] = [
        action
        for action in build_parser()._actions
        if isinstance(action, argparse._SubParsersAction)
    ]
    return action.choices


def test_every_example_is_shown(subtests: pytest.Subtests) -> None:
    """An example that no page includes is not worth keeping."""
    pages = "\n".join(path.read_text(encoding="utf-8") for path in DOCS.rglob("*.md"))
    included = set(re.findall(r'--8<-- "tests/usage/([^":]+)', pages))
    files = {path.relative_to(HERE).as_posix() for path in HERE.rglob("*.console")}
    files |= {path.relative_to(HERE).as_posix() for path in HERE.rglob("[!.]*.toml")}
    files |= {path.relative_to(HERE).as_posix() for path in HERE.glob("*/*.txt")}
    files |= {path.relative_to(HERE).as_posix() for path in HERE.rglob("*.yml")}
    with subtests.test("examples that no page shows"):
        assert files - included == set()
    with subtests.test("pages that show a missing example"):
        assert {name for name in included if not (HERE / name).exists()} == set()


def test_every_option_has_a_help_text() -> None:
    """The reference is made from these texts, and `--help` shows them too."""
    for name, command in commands().items():
        assert command.description, f"{name} has no description"
        for action in command._actions:
            assert action.help, f"{action.dest} of {name} has no help text"


def test_every_command_is_shown_on_slimify_itself() -> None:
    """The guides show what each command makes of slimify's own wheel."""
    guides = (DOCS / "guides").glob("*.md")
    pages = "\n".join(path.read_text(encoding="utf-8") for path in guides)
    calls = "\n".join(re.findall(r"run_on_itself\((.+)\)", pages))
    shown = set(re.findall(r'"slimify (\w+)\b', calls))
    assert shown == set(commands()), "use run_on_itself in the guide"


def test_every_setting_is_an_option() -> None:
    """The table with settings shows the text of the option with the same name."""
    options = {
        option
        for command in commands().values()
        for option in command._option_string_actions
    }
    assert {f"--{key}" for key in KEYS} - options == set()


def test_every_page_is_in_the_navigation() -> None:
    """A page that isn't there can only be found by accident."""

    def pages(entry: object) -> Iterator[str]:
        if isinstance(entry, str):
            yield entry
        elif isinstance(entry, dict | list):
            for part in entry.values() if isinstance(entry, dict) else entry:
                yield from pages(part)

    text = (ROOT / "zensical.toml").read_text(encoding="utf-8")
    listed = sorted(pages(tomllib.loads(text)["project"]["nav"]))
    assert listed == sorted(p.relative_to(DOCS).as_posix() for p in DOCS.rglob("*.md"))


def test_every_module_is_explained() -> None:
    """The page about how slimify is built has a row for each module."""
    text = (DOCS / "contributing" / "architecture.md").read_text(encoding="utf-8")
    modules = {path.stem for path in (ROOT / "src" / "slimify").glob("*.py")}
    rows = set(re.findall(r"^\| `(\w+)` \|", text, flags=re.MULTILINE))
    assert rows == modules - {"__init__", "__main__"}
