"""Run every example in the documentation, and compare what it shows.

The .console files hold commands with their output. Run the tests with the variable
UPDATE_EXAMPLES set to write the current output to them.
"""

import argparse
import os
import re
import shlex
import tomllib
from collections.abc import Iterator
from pathlib import Path

import pytest

from slimify import cli
from slimify._options import build_parser
from slimify._source import slim_source
from slimify.settings import KEYS, SCOPES, Comments, Docstrings, Settings, load_settings
from slimify.slimming import slim_wheel
from tests.demo import CLI, CORE, build_wheel, read_wheel
from tests.usage.files import prepare

HERE = Path(__file__).parent
ROOT = HERE.parent.parent
DOCS = ROOT / "docs"
EXAMPLES = sorted(HERE.glob("*.console"))

# Sizes differ a little between versions of the library that compresses.
NUMBER = re.compile(r"\d+(?:\.\d+)?(?= k?B\b|%| in )")

ENVIRONMENT = re.compile(r"Python 3\.\d+ on \w+ \w+|^# slimify .+", re.MULTILINE)


def run(command: str, capsys: pytest.CaptureFixture[str]) -> str:
    """Run a command such as `NAME=value slimify slim ...` and return its output."""
    words = shlex.split(command)
    with pytest.MonkeyPatch.context() as patch:
        # The examples with dependencies use the packages that they come with.
        patch.setenv("PIP_NO_INDEX", "1")
        patch.setenv("PIP_FIND_LINKS", str(Path("packages").resolve()))
        while "=" in words[0]:
            patch.setenv(*words.pop(0).split("=", 1))
        assert words.pop(0) == "slimify"
        cli.main(words)
    captured = capsys.readouterr()
    return (captured.out + captured.err).replace("\\", "/")


def compare(shown: str, actual: str) -> None:
    """Compare output, and allow a small difference in sizes."""
    # These examples depend on where they run.
    shown, actual = (ENVIRONMENT.sub("here", text) for text in (shown, actual))
    assert re.sub(r" +", " ", NUMBER.sub("N", actual)) == re.sub(
        r" +", " ", NUMBER.sub("N", shown)
    )
    pairs = zip(NUMBER.finditer(shown), NUMBER.finditer(actual), strict=True)
    for expected, found in pairs:
        # A few bytes are already more than 5% of something small.
        margin = 5 if shown.startswith(" B", expected.end()) else 1
        assert float(found[0]) == pytest.approx(
            float(expected[0]), rel=0.05, abs=margin
        )


def split(text: str) -> Iterator[tuple[str, str]]:
    """Yield each command with the output that follows it."""
    for part in re.split(r"^\$ ", text, flags=re.MULTILINE)[1:]:
        command, _, output = part.partition("\n")
        yield command, output


def check(text: str, capsys: pytest.CaptureFixture[str]) -> str:
    """Run the commands in a text, and return the text with their real output."""
    results = [(command, shown, run(command, capsys)) for command, shown in split(text)]
    if "UPDATE_EXAMPLES" not in os.environ:
        for _, shown, actual in results:
            compare(shown.strip(), actual.strip())
    return "\n".join(f"$ {command}\n{actual}" for command, _, actual in results)


@pytest.mark.parametrize("example", EXAMPLES, ids=lambda path: path.stem)
def test_console_example(
    example: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The commands work, and print what the documentation says."""
    prepare(tmp_path)
    monkeypatch.chdir(tmp_path)
    text = example.read_text(encoding="utf-8")
    actual = check(text, capsys)
    if "UPDATE_EXAMPLES" in os.environ:
        example.write_text(actual, encoding="utf-8", newline="\n")


def test_readme(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The README can't include files, so its own text is run."""
    prepare(tmp_path)
    monkeypatch.chdir(tmp_path)
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    blocks = re.findall(r"```console\n(.*?)```", text, flags=re.DOTALL)
    assert blocks
    for block in blocks:
        check(block, capsys)


def test_recording_shows_the_quick_start() -> None:
    """The script of the recording types the commands of the README."""
    tape = (DOCS / "demo.tape").read_text(encoding="utf-8")
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    shown = re.findall(r"^\$ (.+)", text, flags=re.MULTILINE)
    assert re.findall(r'^Type "(slimify .+)"', tape, flags=re.MULTILINE) == shown


def test_readme_links_work_on_pypi() -> None:
    """Relative links break there."""
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    links = re.findall(r"\]\(([^)]+)\)", text)
    assert links
    assert all(link.startswith("https://") for link in links)


def test_configuration_examples(tmp_path: Path) -> None:
    """Both files hold the same settings, and show every key."""
    for name in ("slimify.toml", "pyproject.toml"):
        prepare(tmp_path / name, name)
    one, other = (
        load_settings(directory=tmp_path / name, environ={})
        for name in ("slimify.toml", "pyproject.toml")
    )
    assert one == other
    assert one.comments == ("directives", "todos")
    text = (HERE / "slimify.toml").read_text(encoding="utf-8")
    assert re.findall(r"^[\w-]+", text, flags=re.MULTILINE) == list(KEYS)


def test_config_example(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The output names each of the places that a setting comes from."""
    prepare(tmp_path, "config/slimify.toml")
    monkeypatch.chdir(tmp_path)
    example = HERE / "config" / "config.console"
    actual = check(example.read_text(encoding="utf-8"), capsys)
    for place in ("slimify.toml", "SLIMIFY_DOCSTRINGS", "--comments"):
        assert f"  # from {place}\n" in actual
    if "UPDATE_EXAMPLES" in os.environ:
        example.write_text(actual, encoding="utf-8", newline="\n")


def test_overrides_example(tmp_path: Path) -> None:
    """One module keeps its comments, and another loses its docstrings."""
    one, other = (
        load_settings(config=HERE / "overrides" / name, environ={})
        for name in ("slimify.toml", "pyproject.toml")
    )
    assert one == other
    report = slim_wheel(build_wheel(tmp_path), tmp_path / "out", one)
    assert report.output is not None
    files = read_wheel(report.output)
    assert files["greetings/core.py"].decode() == CORE
    cli_module = files["greetings/cli.py"].decode()
    assert "Run the command." in CLI
    assert "Run the command." not in cli_module, "the docstring is still there"
    assert "# a code, not a name" not in cli_module, "the comment is still there"


def test_private_index_example() -> None:
    """The file is one to commit, so it is accepted and holds no password."""
    path = HERE / "private" / "slimify.toml"
    settings = load_settings(config=path, environ={})
    assert settings.index_url == "https://packages.example.org/simple"


CODE = {
    "comments-directives": Settings(comments=("directives",)),
    "comments-todos": Settings(comments=("todos",)),
    "comments-all": Settings(comments=("all",)),
    "docstrings-sections": Settings(docstrings=("sections",)),
    "docstrings-doctests": Settings(docstrings=("doctests",)),
    "docstrings-details": Settings(docstrings=("details",)),
    "docstrings-all": Settings(docstrings=("all",)),
    "docstrings-private": Settings(docstrings=("private:all",)),
}


@pytest.mark.parametrize("name", CODE)
def test_code_example(name: str) -> None:
    """The code after slimming is what slimify makes of the original."""
    source = (HERE / "code" / "original.txt").read_text(encoding="utf-8")
    result = slim_source(source.encode(), CODE[name]).decode()
    path = HERE / "code" / f"{name}.txt"
    if "UPDATE_EXAMPLES" in os.environ:
        path.write_text(result, encoding="utf-8", newline="\n")
    assert result == path.read_text(encoding="utf-8")
    assert result != source


def test_every_choice_has_an_example() -> None:
    """Each kind of comment and part of a docstring is shown and explained."""
    names = [f"comments-{kind}" for kind in Comments]
    names += [f"docstrings-{part}" for part in Docstrings]
    assert sorted([*names, "docstrings-private"]) == sorted(CODE)
    page = (DOCS / "guides" / "slimming.md").read_text(encoding="utf-8")
    assert all(f"| `{choice}` |" in page for choice in (*Comments, *Docstrings))
    assert all(f"`{scope}`" in page for scope in SCOPES)


def test_every_example_is_shown() -> None:
    """An example that no page includes is not worth keeping."""
    pages = "\n".join(path.read_text(encoding="utf-8") for path in DOCS.rglob("*.md"))
    included = set(re.findall(r'--8<-- "tests/usage/([^":]+)', pages))
    files = {path.relative_to(HERE).as_posix() for path in HERE.rglob("*.console")}
    files |= {path.relative_to(HERE).as_posix() for path in HERE.rglob("[!.]*.toml")}
    files |= {path.relative_to(HERE).as_posix() for path in HERE.glob("*/*.txt")}
    files |= {path.relative_to(HERE).as_posix() for path in HERE.rglob("*.yml")}
    assert files <= included
    assert all((HERE / name).exists() for name in included)


def test_every_option_is_documented() -> None:
    """The reference is made from these texts, and `--help` shows them too."""
    [commands] = [
        action
        for action in build_parser()._actions
        if isinstance(action, argparse._SubParsersAction)
    ]
    for name, command in commands.choices.items():
        assert command.description, name
        for action in command._actions:
            assert action.help, f"{name} {action.dest}"


def test_every_command_is_shown_on_slimify_itself() -> None:
    """The guides show what each command makes of slimify's own wheel."""
    [commands] = [
        action
        for action in build_parser()._actions
        if isinstance(action, argparse._SubParsersAction)
    ]
    guides = (DOCS / "guides").glob("*.md")
    pages = "\n".join(path.read_text(encoding="utf-8") for path in guides)
    calls = "\n".join(re.findall(r"run_on_itself\((.+)\)", pages))
    shown = set(re.findall(r'"slimify (\w+)\b', calls))
    assert shown == set(commands.choices), "use run_on_itself in the guide"


def test_every_setting_is_an_option() -> None:
    """The table with settings shows the text of the option with the same name."""
    [commands] = [
        action
        for action in build_parser()._actions
        if isinstance(action, argparse._SubParsersAction)
    ]
    options = {
        option
        for command in commands.choices.values()
        for option in command._option_string_actions
    }
    assert {f"--{key}" for key in KEYS} <= options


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
