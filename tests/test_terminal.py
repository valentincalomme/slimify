"""Tests for the colours and the progress, which only people at a terminal see."""

import ctypes
import io
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from types import SimpleNamespace

import pytest

from slimify import _terminal
from slimify._progress import step, track
from slimify._terminal import ProgressLine, bar, bold, has_colors, plain, red, show
from slimify.settings import Settings
from slimify.slimming import slim_wheel
from tests.demo import build_wheel


class Screen(io.StringIO):
    """A terminal that remembers everything that was written to it."""

    def isatty(self) -> bool:
        """Say that someone is looking."""
        return True

    def wait_for(self, text: str) -> None:
        """Wait until the thread that draws has written this."""
        end = time.monotonic() + 10
        while text not in self.getvalue():
            assert time.monotonic() < end, f"{text!r} is not in {self.getvalue()!r}"
            time.sleep(0.001)


@pytest.fixture
def screen(monkeypatch: pytest.MonkeyPatch) -> Screen:
    """Return a terminal where progress shows immediately."""
    monkeypatch.setattr(_terminal, "DELAY", 0)
    monkeypatch.setattr(_terminal, "INTERVAL", 0.001)
    return Screen()


class TestWhenThereAreColors:
    """Codes for colours are garbage in a file, so slimify has to be sure."""

    @pytest.mark.parametrize(
        ("stream", "variables", "expected"),
        [
            pytest.param(Screen(), {}, True, id="terminal"),
            pytest.param(io.StringIO(), {}, False, id="file"),
            pytest.param(Screen(), {"TERM": "dumb"}, False, id="simple terminal"),
            pytest.param(Screen(), {"NO_COLOR": "1"}, False, id="not wanted"),
            pytest.param(Screen(), {"NO_COLOR": ""}, True, id="empty variable"),
            pytest.param(io.StringIO(), {"FORCE_COLOR": "1"}, True, id="forced"),
            pytest.param(
                Screen(), {"FORCE_COLOR": "1", "NO_COLOR": "1"}, False, id="both"
            ),
        ],
    )
    def test_depends_on_the_stream_and_the_environment(
        self,
        stream: io.StringIO,
        variables: dict[str, str],
        monkeypatch: pytest.MonkeyPatch,
        *,
        expected: bool,
    ) -> None:
        """What someone asks for wins over what slimify finds out."""
        monkeypatch.setattr("sys.platform", "linux")
        for name, value in variables.items():
            monkeypatch.setenv(name, value)
        assert has_colors(stream) is expected

    @pytest.mark.parametrize(
        "result", [pytest.param(1, id="new"), pytest.param(0, id="old")]
    )
    def test_depends_on_the_console_of_windows(
        self, result: int, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """An old one can't turn them on, and would show the codes."""
        kernel = SimpleNamespace(
            GetStdHandle=lambda number: number,
            SetConsoleMode=lambda _, mode: result if mode & 4 else 0,
        )
        windll = SimpleNamespace(kernel32=kernel)
        monkeypatch.setattr(ctypes, "windll", windll, raising=False)
        monkeypatch.setattr("sys.platform", "win32")
        assert has_colors(Screen()) is bool(result)


class TestShow:
    """The text is the same with and without colours."""

    def test_leaves_the_codes_out_of_a_file(self) -> None:
        """Bars go too, because they only exist in colour."""
        file = io.StringIO()
        show(f"{bar(0.5, 4)}{bold(red('large'))} file", file)
        assert file.getvalue() == "large file\n"

    @pytest.mark.parametrize(
        ("share", "filled"),
        [
            pytest.param(0, 0, id="nothing"),
            pytest.param(0.5, 5, id="half"),
            pytest.param(1, 10, id="all"),
            pytest.param(1.2, 10, id="more than all"),
        ],
    )
    def test_bars_are_as_long_as_the_share(self, share: float, filled: int) -> None:
        """The column has the same width each time, so what follows is aligned."""
        text = bar(share, 10)
        assert text == f"\x1b[46m{' ' * filled}\x1b[49m{' ' * (12 - filled)}"
        assert plain(text) == ""


class TestProgressLine:
    """It shows that slimify is busy, and leaves nothing behind."""

    def test_shows_each_step_until_the_work_is_done(
        self, screen: Screen, subtests: pytest.Subtests
    ) -> None:
        """The report comes where the line was."""
        with ProgressLine(screen) as line:
            step("Asking pip")
            screen.wait_for("Asking pip")
            for item in track(["a", "b"], "Writing files"):
                screen.wait_for("Writing files")
                if item == "b":
                    screen.wait_for("50%")
                    line.write("Needed: b")
        text = screen.getvalue()
        with subtests.test("a message gets a line of its own"):
            assert f"{_terminal.ERASE_LINE}Needed: b\n" in text
        with subtests.test("the line is erased at the end"):
            assert "Writing" not in text.rpartition(_terminal.ERASE_LINE)[2]

    def test_is_gone_after_an_error(self, screen: Screen) -> None:
        """Otherwise the message would be printed behind it."""

        def fail() -> None:
            with ProgressLine(screen):
                screen.wait_for("0s")
                message = "broken"
                raise ValueError(message)

        with pytest.raises(ValueError, match="broken"):
            fail()
        assert screen.getvalue().endswith(_terminal.ERASE_LINE)

    def test_does_not_flash_by(self) -> None:
        """Most commands are done before there is anything to wait for."""
        screen = Screen()
        with ProgressLine(screen):
            step("Writing files")
        assert screen.getvalue() == ""

    def test_respects_no_color(
        self, screen: Screen, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Someone who can't use colours still wants to know how far it is."""
        monkeypatch.setenv("NO_COLOR", "1")
        with ProgressLine(screen):
            step("Asking pip")
            screen.wait_for("Asking pip 0s")

    def test_escapes_names(self, screen: Screen) -> None:
        """The name of a wheel can hold anything, also codes for the terminal."""
        with ProgressLine(screen):
            step("Reading \x1b[31m.whl")
            screen.wait_for(r"Reading \x1b[31m.whl")


class TestTrack:
    """The work reports how far it is, and does the same if nobody listens."""

    @pytest.fixture
    def seen(self, monkeypatch: pytest.MonkeyPatch) -> Iterator[list[tuple[str, int]]]:
        """Return the steps that were reported, with the percentage."""
        steps: list[tuple[str, int]] = []
        monkeypatch.setattr(_terminal, "DELAY", 60)
        with ProgressLine(Screen()) as line:

            def update(label: str, done: int, total: int) -> None:
                steps.append((label, 100 * done // total if total else 0))

            with _terminal.listen(update):
                yield steps
            assert line.state == ("", 0, 0)

    def test_large_items_count_for_more(self, seen: list[tuple[str, int]]) -> None:
        """One library can be most of a wheel."""
        size: Callable[[str], int] = len
        assert list(track(["a" * 90, "b" * 10], "Work", size)) == ["a" * 90, "b" * 10]
        assert seen == [("Work", 0), ("Work", 90)]

    def test_slimming_says_what_it_does(
        self, seen: list[tuple[str, int]], tmp_path: Path
    ) -> None:
        """These are the steps that take long for a large wheel."""
        slim_wheel(build_wheel(tmp_path), None, Settings(comments=("all",)))
        assert list(dict.fromkeys(label for label, _ in seen)) == [
            "Looking for unnecessary files",
            "Shortening modules",
            "Writing files",
        ]
        percentages = [done for label, done in seen if label == "Writing files"]
        assert percentages == sorted(percentages), "progress went back"
