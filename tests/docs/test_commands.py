"""Tests for what the pages get from docs/commands.py.

Building the site runs this code too. These show what it does when something is wrong,
and need no D2.
"""

import re
import subprocess
from pathlib import Path

import pytest

from tests.demo import build_wheel
from tests.usage.files import serve_releases

# Only the group `docs` has what this needs. If it doesn't load for another reason, the
# check of the coverage fails.
commands = pytest.importorskip("docs.commands")
fences = pytest.importorskip("pymdownx.superfences")
macros = pytest.importorskip("zensical.extensions.macros")


@pytest.fixture
def _wheel(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Take the wheel of `greetings` for that of slimify."""
    build_wheel(tmp_path / "dist")
    monkeypatch.setattr(commands, "ROOT", tmp_path)


def test_pages_get_what_the_code_knows(subtests: pytest.Subtests) -> None:
    """Each table in the reference starts from one of these."""
    page = macros.MacroEnv()
    commands.define_env(page)
    found = page.variables
    with subtests.test("settings"):
        settings = found["settings"]
        assert isinstance(settings, list)
        assert settings[0][:2] == ("comments", "SLIMIFY_COMMENTS")
    with subtests.test("inputs of the action"):
        assert "wheels" in str(found["action_inputs"])
    with subtests.test("recipes, with the arguments that they need"):
        assert "just change TYPE" in str(found["recipes"])
    with subtests.test("forms for issues"):
        assert "template=bug.yml" in str(found["issue_forms"])
    with subtests.test("functions"):
        assert {"names", "tables", "run_on_itself"} <= page.macros.keys()


def test_tables_leave_out_help() -> None:
    """Every command has `--help`, so it would only be noise."""
    page = macros.MacroEnv()
    commands.define_env(page)
    # This command only has options, so without help one of its groups is empty.
    [config] = [c for c in page.variables["commands"] if c.prog == "slimify config"]
    tables = dict(commands.tables(config))
    assert "Positional arguments" not in tables
    assert list(tables["Options"]) == ["-v, --verbose"]


@pytest.mark.parametrize(
    ("size", "text"),
    [(1_234_000_000_000, "1.2 TB"), (56_700_000_000_000, "57 TB")],
)
def test_estimates_have_two_digits(size: int, text: str) -> None:
    """More would look as if we know."""
    assert commands.terabytes(size) == text


def test_names_have_a_fixed_order() -> None:
    """A set has another order each time, and then the page would change for nothing."""
    assert commands.names({"tox.ini", "Makefile", ".env"}) == (
        "`.env`, `Makefile`, `tox.ini`"
    )


def test_shares_are_percentages() -> None:
    """The study says how many digits make sense."""
    assert commands.percent(0.1234) == "12.3%"
    assert commands.percent(0.1234, 0) == "12%"


@pytest.mark.usefixtures("_wheel")
class TestSlimifyOnItself:
    """Guides show what slimify makes of its own wheel."""

    def test_shows_commands_with_their_output(self) -> None:
        """A failed check is an answer too, so exit code 1 is fine."""
        shown = commands.run_on_itself(
            "slimify check dist/*.whl", "slimify slim dist/*.whl -o slimmed"
        )
        assert shown.startswith("```console\n$ slimify check dist/*.whl\n")
        assert "Written to slimmed" in shown

    def test_shows_images_below_the_output(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """No file of the site has them, so they are in the page."""
        with serve_releases(tmp_path / "releases") as url:
            monkeypatch.setenv("PIP_INDEX_URL", url)
            page = commands.run_on_itself("slimify history greetings -o size.svg")
        text, _, image = page.partition("```\n\n")
        assert "greetings (3 releases)" in text
        assert image.startswith('<img alt="size.svg" src="data:image/svg+xml;base64,')

    def test_ignores_the_settings_of_who_builds_the_site(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Otherwise the page would differ from one computer to the next."""
        monkeypatch.setenv("SLIMIFY_COMMENTS", "all")
        assert "comments = []  # default" in commands.run_on_itself("slimify config")

    def test_only_runs_slimify(self) -> None:
        """A page is not the place for other programs."""
        with pytest.raises(ValueError, match="only slimify can run here, not rm"):
            commands.run_on_itself("rm dist/*.whl")

    def test_fails_with_the_command(self) -> None:
        """The page would show an error message as if it were an example."""
        with pytest.raises(RuntimeError, match=r"missing\*\.whl failed"):
            commands.run_on_itself("slimify inspect missing*.whl")

    def test_measures_a_setting(self) -> None:
        """More to remove gives a higher number."""
        less = commands.measure_itself()
        more = commands.measure_itself(comments="all", docstrings="all")
        assert float(more.rstrip("%")) > float(less.rstrip("%")) > 0


def test_a_missing_wheel_is_explained(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Someone who starts Zensical directly has not built it."""
    monkeypatch.setattr(commands, "ROOT", tmp_path)
    with pytest.raises(FileNotFoundError, match="Use `just docs`"):
        commands.measure_itself()


class TestChanges:
    """Guides show what a setting changes in a function of slimify."""

    def test_are_shown_as_a_difference(self) -> None:
        """The function is picked, so only the form is known."""
        shown = commands.change_itself(docstrings="all")
        assert re.match(r'```diff title="src/slimify/\w+\.py"\n', shown)
        assert re.search(r'^-\s+"""', shown, re.MULTILINE), "no docstring goes"

    def test_can_be_missing(self) -> None:
        """Slimify may have nothing of a kind, and the page has to say so."""
        shown = commands.change_itself()
        assert shown == "No function of slimify has anything that this removes."


class TestRecordings:
    """A page shows a recording that is only made later, when the site is published."""

    def test_are_shown_with_a_description(self) -> None:
        """Quotes in it don't end the attribute."""
        shown = commands.recording("inspect", 'Shows "bars"')
        assert shown.startswith('<img alt="Shows &quot;bars&quot;" src="../../assets/')

    def test_stop_the_build_without_a_script(self) -> None:
        """Otherwise nobody would notice the missing image."""
        with pytest.raises(FileNotFoundError, match=r"nothing\.tape doesn't exist"):
            commands.recording("nothing", "")


class TestDrawings:
    """D2 turns a block of code into a drawing."""

    @pytest.fixture
    def started(self, monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
        """Stand in for D2, and return the commands that were used."""
        started: list[list[str]] = []

        def run(command: list[str], **_: object) -> subprocess.CompletedProcess[str]:
            started.append(command)
            return subprocess.CompletedProcess(command, 0, "<svg/>")

        monkeypatch.setattr(subprocess, "run", run)
        return started

    @pytest.mark.parametrize(
        ("mise", "program"),
        [
            pytest.param("/bin/mise", "mise", id="with the version from mise"),
            pytest.param(None, "d2", id="with what is installed"),
        ],
    )
    def test_are_part_of_the_page(
        self,
        started: list[list[str]],
        monkeypatch: pytest.MonkeyPatch,
        mise: str | None,
        program: str,
    ) -> None:
        """An image couldn't get the colours of the site."""
        monkeypatch.setattr("shutil.which", lambda _: mise)
        assert commands.draw("a -> b") == '<div class="d2"><svg/></div>'
        assert started[0][0] == program

    @pytest.mark.parametrize(
        ("error", "reason"),
        [
            pytest.param(FileNotFoundError("no d2"), "no d2", id="not installed"),
            pytest.param(
                subprocess.CalledProcessError(1, "d2", stderr="line 1: oops"),
                "line 1: oops",
                id="a mistake in the drawing",
            ),
        ],
    )
    def test_stop_the_build_if_they_fail(
        self, monkeypatch: pytest.MonkeyPatch, error: Exception, reason: str
    ) -> None:
        """After another kind of error, the page would show the code instead."""

        def fail(*_: object, **__: object) -> None:
            raise error

        monkeypatch.setattr(subprocess, "run", fail)
        with pytest.raises(fences.SuperFencesException, match=reason):
            commands.draw("a -> b")
