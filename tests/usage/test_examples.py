"""Run every example in the documentation, and compare what it shows.

The .console files hold commands with their output. Run the tests with the variable
UPDATE_EXAMPLES set to write the current output to them.
"""

import json
import os
import re
import shlex
from collections.abc import Iterator
from pathlib import Path

import pytest

from slimify import cli
from slimify._source import slim_source
from slimify._target import ANYWHERE, find_target
from slimify.settings import (
    KEYS,
    SCOPES,
    Code,
    Comments,
    Docstrings,
    Settings,
    load_settings,
)
from slimify.slimming import slim_wheel
from tests.demo import CLI, CORE, build_wheel, read_wheel, written
from tests.usage.files import find_packages, prepare, serve_releases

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
        for name, value in find_packages(Path()).items():
            patch.setenv(name, value)
        while "=" in words[0]:
            patch.setenv(*words.pop(0).split("=", 1))
        assert words.pop(0) == "slimify"
        if words[0] == "history":
            # Dates and earlier releases need a real index, which pip then knows about.
            with serve_releases(Path("releases")) as url:
                patch.setenv("PIP_INDEX_URL", url)
                cli.main(words)
        else:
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


class TestCommands:
    """The commands work, and print what the documentation says."""

    @pytest.mark.parametrize("example", EXAMPLES, ids=lambda path: path.stem)
    def test_of_a_console_file(
        self,
        example: Path,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """With UPDATE_EXAMPLES set, this writes the output instead."""
        prepare(tmp_path)
        monkeypatch.chdir(tmp_path)
        text = example.read_text(encoding="utf-8")
        actual = check(text, capsys)
        if "UPDATE_EXAMPLES" in os.environ:
            example.write_text(actual, encoding="utf-8", newline="\n")

    def test_of_the_readme(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """The README can't include files, so its own text is run."""
        prepare(tmp_path)
        monkeypatch.chdir(tmp_path)
        text = (ROOT / "README.md").read_text(encoding="utf-8")
        blocks = re.findall(r"```console\n(.*?)```", text, flags=re.DOTALL)
        assert blocks, "no commands were found"
        for block in blocks:
            check(block, capsys)

    def test_of_the_recording_are_those_of_the_readme(self) -> None:
        """The script of the recording types the commands of the README."""
        tape = (DOCS / "demo.tape").read_text(encoding="utf-8")
        text = (ROOT / "README.md").read_text(encoding="utf-8")
        shown = re.findall(r"^\$ (.+)", text, flags=re.MULTILINE)
        assert re.findall(r'^Type "(slimify .+)"', tape, flags=re.MULTILINE) == shown

    def test_of_the_recording_have_the_colours_of_the_site(
        self, subtests: pytest.Subtests
    ) -> None:
        """VHS can't read the stylesheet, so its script repeats a few colours of it."""
        look = DOCS / "recordings" / "_look.tape"
        tape = look.read_text(encoding="utf-8")
        css = (DOCS / "assets" / "extra.css").read_text(encoding="utf-8")
        theme = json.loads(tape.split("\nSet Theme ")[1].splitlines()[0])
        dark = css.split('[data-md-color-scheme="slate"] {')[1].split("}")[0]
        site = dict(re.findall(r"--md-([\w-]+): (#\w+);", dark))
        for name, variable in (
            ("background", "code-bg-color"),
            ("foreground", "code-fg-color"),
            ("green", "accent-fg-color"),
            ("yellow", "code-hl-function-color"),
            ("red", "code-hl-number-color"),
        ):
            with subtests.test(name):
                assert theme[name] == site[variable]


class TestConfiguration:
    """The files with settings can be copied as they are."""

    def test_both_files_show_every_setting(
        self, tmp_path: Path, subtests: pytest.Subtests
    ) -> None:
        """Both files hold the same settings, and show every key."""
        for name in ("slimify.toml", "pyproject.toml"):
            prepare(tmp_path / name, name)
        one, other = (
            load_settings(directory=tmp_path / name, environ={})
            for name in ("slimify.toml", "pyproject.toml")
        )
        text = (HERE / "slimify.toml").read_text(encoding="utf-8")
        with subtests.test("the files hold the same settings"):
            assert one == other
        with subtests.test("the settings are read"):
            assert one.comments == ("directives", "todos")
        with subtests.test("every setting is shown"):
            assert re.findall(r"^[\w-]+", text, flags=re.MULTILINE) == list(KEYS)

    def test_config_names_where_each_setting_comes_from(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
        subtests: pytest.Subtests,
    ) -> None:
        """The example has a setting from each of the places."""
        prepare(tmp_path, "config/slimify.toml")
        monkeypatch.chdir(tmp_path)
        example = HERE / "config" / "config.console"
        actual = check(example.read_text(encoding="utf-8"), capsys)
        for place in ("slimify.toml", "SLIMIFY_DOCSTRINGS", "--comments"):
            with subtests.test(place):
                assert f"  # from {place}" in actual
        if "UPDATE_EXAMPLES" in os.environ:
            example.write_text(actual, encoding="utf-8", newline="\n")

    def test_overrides_change_single_modules(
        self, tmp_path: Path, subtests: pytest.Subtests
    ) -> None:
        """One module keeps its comments, and another loses its docstrings."""
        one, other = (
            load_settings(config=HERE / "overrides" / name, environ={})
            for name in ("slimify.toml", "pyproject.toml")
        )
        with subtests.test("the files hold the same settings"):
            assert one == other
        report = slim_wheel(build_wheel(tmp_path), tmp_path / "out", one)
        files = read_wheel(written(report))
        with subtests.test("one module stays as it was"):
            assert files["greetings/core.py"].decode() == CORE
        cli_module = files["greetings/cli.py"].decode()
        for text in ("Run the command.", "# a code, not a name"):
            with subtests.test("the other module loses this", text=text):
                assert text in CLI
                assert text not in cli_module

    def test_private_index_has_no_password(self) -> None:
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
    **{f"code-{kind}": Settings(code=(kind,)) for kind in Code},
}
# The guide says that the examples for `code` are for this wheel.
LINUX_WHEEL = "demo-1.0-cp313-cp313-manylinux_2_28_x86_64.whl"


class TestCodeBeforeAndAfter:
    """The guide shows what each setting makes of the same code."""

    @pytest.mark.parametrize("name", CODE)
    def test_is_what_slimify_makes_of_it(self, name: str) -> None:
        """The code after slimming is what slimify makes of the original."""
        is_code = name.startswith("code-")
        original = HERE / "code" / ("program.txt" if is_code else "original.txt")
        source = original.read_text(encoding="utf-8")
        target = find_target(LINUX_WHEEL, "") if is_code else ANYWHERE
        result = slim_source(source.encode(), CODE[name], target=target).decode()
        path = HERE / "code" / f"{name}.txt"
        if "UPDATE_EXAMPLES" in os.environ:
            path.write_text(result, encoding="utf-8", newline="\n")
        assert result == path.read_text(encoding="utf-8")
        assert result != source, "the example shows no difference"

    def test_every_choice_has_an_example(self, subtests: pytest.Subtests) -> None:
        """Each kind of comment and part of a docstring is shown and explained."""
        names = [f"comments-{kind}" for kind in Comments]
        names += [f"docstrings-{part}" for part in Docstrings]
        names += [f"code-{kind}" for kind in Code]
        with subtests.test("code before and after"):
            assert sorted([*names, "docstrings-private"]) == sorted(CODE)
        page = (DOCS / "guides" / "slimming.md").read_text(encoding="utf-8")
        with subtests.test("rows in the tables of the guide"):
            choices = [*Comments, *Docstrings, *Code]
            assert [c for c in choices if f"| `{c}` |" not in page] == []
        with subtests.test("the wheel in the guide"):
            assert f"`{LINUX_WHEEL}`" in page
        with subtests.test("scopes in the guide"):
            assert [scope for scope in SCOPES if f"`{scope}`" not in page] == []
