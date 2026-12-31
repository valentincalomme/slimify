"""Check what the page about privacy says that slimify removes, and what it leaves."""

import os
from pathlib import Path

import pytest

from slimify.settings import Settings, load_settings
from slimify.slimming import SlimReport, slim_wheel
from tests.demo import build_wheel, read_wheel

EXAMPLES = Path(__file__).parent / "privacy"
NOTE = "ask Dana"


@pytest.fixture
def settings() -> Settings:
    """Return the settings that the page recommends."""
    return load_settings(directory=EXAMPLES, environ={})


def slim(
    directory: Path, path: str, content: str, settings: Settings
) -> tuple[SlimReport, dict[str, bytes]]:
    """Slim a wheel with one extra file, and return the report and the new files."""
    wheel = build_wheel(directory / "dist", {path: content})
    report = slim_wheel(wheel, directory / "slimmed", settings)
    assert report.output is not None, "slimify wrote no wheel"
    return report, read_wheel(report.output)


class TestWhatGoes:
    """Notes between developers don't reach the people who install the wheel."""

    def test_notes_leave_the_example(self, tmp_path: Path, settings: Settings) -> None:
        """The page shows the module before and after, as slimify writes it."""
        before = (EXAMPLES / "before.txt").read_text(encoding="utf-8")
        _, files = slim(tmp_path, "greetings/sessions.py", before, settings)
        actual = files["greetings/sessions.py"].decode()

        after = EXAMPLES / "after.txt"
        if "UPDATE_EXAMPLES" in os.environ:
            after.write_text(actual, encoding="utf-8", newline="\n")
        assert actual == after.read_text(encoding="utf-8"), "after.txt is out of date"
        for note in ("Acme", "TODO", "Nobody checks"):
            assert note in before, f"the example no longer shows {note!r}"
            assert note not in actual, f"{note!r} is still in the wheel"

    @pytest.mark.parametrize(
        ("path", "content"),
        [
            pytest.param(
                "greetings/extra.py",
                f"# Copyright 2026 Greetings\n# TODO: {NOTE}\nx = 1\n",
                id="todo-next-to-licence",
            ),
            pytest.param("greetings/extra.pyi", f"x: int  # {NOTE}\n", id="type-stub"),
        ],
    )
    def test_note_leaves_the_places_that_are_easy_to_forget(
        self, path: str, content: str, tmp_path: Path, settings: Settings
    ) -> None:
        """The licence and the stub stay, and the note in them doesn't."""
        _, files = slim(tmp_path, path, content, settings)
        assert NOTE not in files[path].decode(), f"the note is still in {path}"

    def test_a_test_about_an_open_bug_leaves_by_default(self, tmp_path: Path) -> None:
        """Tests go without any settings."""
        test = (EXAMPLES / "shipped_test.txt").read_text(encoding="utf-8")
        path = "greetings/tests/test_sessions.py"
        _, files = slim(tmp_path, path, test, Settings())
        assert path not in files, "the test is still in the wheel"


class TestWhatStays:
    """The page warns about each of these, because slimify leaves them alone."""

    def test_comments_stay_by_default(self, tmp_path: Path) -> None:
        """Removing comments is a choice."""
        path = "greetings/extra.py"
        _, files = slim(tmp_path, path, f"x = 1  # {NOTE}\n", Settings())
        assert NOTE in files[path].decode(), "a comment went without being asked for"

    @pytest.mark.parametrize(
        ("path", "content"),
        [
            pytest.param(
                "greetings/extra.py",
                f"# Copyright 2026 Greetings\n# {NOTE}\nx = 1\n",
                id="comment-next-to-licence",
            ),
            pytest.param(
                "greetings/extra.py", f"raise OSError('{NOTE}')\n", id="text-in-code"
            ),
            pytest.param(
                "greetings/extra.py", f'"""Public. {NOTE}"""\n', id="public-docstring"
            ),
            pytest.param(
                "greetings/extra.pyi",
                f"x: A  # type: ignore {NOTE}\n",
                id="comment-for-type-checkers",
            ),
            pytest.param(
                "greetings/extra.pyi", f'"""{NOTE}"""\n', id="docstring-in-type-stub"
            ),
            pytest.param("greetings/extra.js", f"// {NOTE}\n", id="other-language"),
            pytest.param("greetings/notes.txt", NOTE, id="unknown-file"),
            pytest.param(
                "greetings-1.0.data/scripts/greet-all",
                f"#!python\n# {NOTE}\n",
                id="script",
            ),
        ],
    )
    def test_note_stays(
        self, path: str, content: str, tmp_path: Path, settings: Settings
    ) -> None:
        """A note in this place is still in the wheel, so people have to look."""
        _, files = slim(tmp_path, path, content, settings)
        assert NOTE in files[path].decode(), f"{path} changed, so correct the page"

    def test_unreadable_module_stays_and_is_reported(
        self, tmp_path: Path, settings: Settings
    ) -> None:
        """Slimify can't change what it can't parse, and says so."""
        path = "greetings/extra.py"
        report, files = slim(tmp_path, path, f"print 'x'  # {NOTE}\n", settings)
        assert NOTE in files[path].decode(), "a module changed that can't be parsed"
        assert [file.path for file in report.skipped] == [path], "nobody was warned"
