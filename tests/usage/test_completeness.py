"""Tests that nothing is missing from the documentation, or left behind in it."""

import argparse
import importlib
import math
import re
import tomllib
from collections.abc import Iterator, Mapping
from pathlib import Path

import pytest

from slimify import _code, _comments, _rules, _trim
from slimify._options import build_parser
from slimify.settings import KEYS
from tests.usage.test_examples import DOCS, HERE, ROOT

# What they share is in files that start with an underscore.
RECORDINGS = sorted((DOCS / "recordings").glob("[!_]*.tape"))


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


def test_every_recording_is_shown() -> None:
    """A recording that no page shows is made for nothing."""
    guides = (DOCS / "guides").glob("*.md")
    pages = "\n".join(path.read_text(encoding="utf-8") for path in guides)
    shown = set(re.findall(r'recording\("(\w+)"', pages))
    assert shown == {path.stem for path in RECORDINGS}


@pytest.mark.parametrize("script", RECORDINGS, ids=lambda path: path.stem)
def test_recording_shows_its_example(script: Path, subtests: pytest.Subtests) -> None:
    """The recording and the text next to it have the same commands and output."""
    tape = script.read_text(encoding="utf-8")
    example = (HERE / f"{script.stem}.console").read_text(encoding="utf-8").strip()
    with subtests.test("it has a name of its own"):
        assert f"Output site/assets/recordings/{script.stem}.gif\n" in tape
    with subtests.test("it types the commands of the example"):
        typed = re.findall(r"^Type ([\"'`])(.+)\1$", tape, flags=re.MULTILINE)
        shown = re.findall(r"^\$ (.+)", example, flags=re.MULTILINE)
        assert [command for _, command in typed] == shown
    with subtests.test("all lines fit"):
        # VHS shows 82 characters of 31.2 pixels high, and has 28 pixels around them.
        lines = [line for line in example.splitlines() if line]
        rows = sum(math.ceil(len(line) / 82) for line in lines)
        rows += example.count("\n\n") + 1  # the empty lines, and the prompt at the end
        [height] = re.findall(r"^Set Height (\d+)$", tape, flags=re.MULTILINE)
        assert int(height) >= rows * 31.2 + 2 * 28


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


def test_every_option_is_in_a_guide() -> None:
    """The reference says what an option does, and a guide when someone needs it."""
    folders = (DOCS / "guides", DOCS / "start", HERE)
    text = "\n".join(
        path.read_text(encoding="utf-8")
        for folder in folders
        for path in folder.rglob("*")
        if path.suffix in {".md", ".console"}
    )
    options = {
        option
        for command in commands().values()
        for option in command._option_string_actions
        if option.startswith("--") and option != "--help"
    }
    assert {
        option
        for option in options
        # For a setting, a guide can also show how it is written in a file.
        if not re.search(rf"{option}(?![\w-])", text)
        and not (option[2:] in KEYS and re.search(rf"`{option[2:]}`", text))
    } == set()


def test_every_public_name_is_in_the_reference(subtests: pytest.Subtests) -> None:
    """The reference shows what `__all__` has of each module, with all its fields."""
    reference = (DOCS / "reference" / "api.md").read_text(encoding="utf-8")
    examples = (HERE / "test_api.py").read_text(encoding="utf-8")
    paths = (ROOT / "src" / "slimify").glob("[!_]*.py")
    modules = {path.stem for path in paths} - {"cli"}
    with subtests.test("modules in the reference"):
        shown = re.findall(r"^::: slimify\.(\w+)$", reference, flags=re.MULTILINE)
        assert set(shown) == modules
    for name in sorted(modules):
        public = importlib.import_module(f"slimify.{name}").__all__
        with subtests.test(f"functions of {name} without an example"):
            functions = {found for found in public if found.islower()}
            assert {f for f in functions if f"{f}(" not in examples} == set()


def test_everything_that_slimify_recognizes_is_listed() -> None:
    """The page shows each list of names, so only a new list can be missing."""
    page = (DOCS / "reference" / "recognized.md").read_text(encoding="utf-8")
    lists = {
        name
        for module in (_code, _comments, _rules, _trim)
        for name, value in vars(module).items()
        if name.isupper() and isinstance(value, frozenset | tuple)
    }
    # These are not names, but the places in a syntax tree where statements can be.
    assert {name for name in lists - {"BLOCKS"} if f".{name})" not in page} == set()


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
