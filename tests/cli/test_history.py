"""Tests for `slimify history`."""

import json
from collections.abc import Iterator
from pathlib import Path

import pytest

from slimify._terminal import yellow
from tests.cli.conftest import Slimify
from tests.demo import build_wheel
from tests.server import IndexServer, serve

MORE = {"greetings/more.txt": "some more text"}


@pytest.fixture(autouse=True)
def server(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[IndexServer]:
    """Run an index with two releases."""
    monkeypatch.chdir(tmp_path)
    with serve() as index:
        index.add_all(
            {
                build_wheel(Path("old")): "2026-01-02",
                build_wheel(Path("new"), MORE, "1.1"): "2026-03-04",
            }
        )
        monkeypatch.setenv("SLIMIFY_INDEX_URL", index.url)
        yield index


class TestText:
    """`slimify history` shows a line for each release."""

    def test_shows_each_release(
        self, slimify: Slimify, subtests: pytest.Subtests
    ) -> None:
        """The oldest is at the top, and the last line has the conclusion."""
        result = slimify("history", "greetings")
        assert result.code == 0, result.err
        lines = result.out.splitlines()
        assert lines[0] == "greetings (2 releases)"
        with subtests.test("releases"):
            assert [line.split()[:2] for line in lines[3:5]] == [
                ["1.0", "2026-01-02"],
                ["1.1", "2026-03-04"],
            ]
        with subtests.test("conclusion"):
            assert lines[-1].startswith("The wheel of 1.1 is ")
            assert lines[-1].endswith("%) larger than of 1.0.")

    def test_says_when_it_shrank(self, slimify: Slimify, server: IndexServer) -> None:
        """A later release can also be smaller."""
        small = build_wheel(Path("small"), {"greetings/core.py": ""}, "1.2")
        server.add_all({small: "2026-04-05"})
        assert "%) smaller than of 1.0." in slimify("history", "greetings").out

    def test_says_how_many_it_left_out(self, slimify: Slimify) -> None:
        """Otherwise it looks as if these are all."""
        result = slimify("history", "greetings", "--limit", "1")
        assert result.out.startswith("greetings (1 of 2 releases)\n")
        assert "The wheel of" not in result.out, "there is nothing to compare"

    def test_names_what_it_could_not_measure(
        self, slimify: Slimify, server: IndexServer
    ) -> None:
        """The index has no date for it either."""
        server.add("greetings-1.2-py3-none-any.whl", b"broken")
        result = slimify("history", "greetings")
        assert "can't be measured:\n  1.2: not a readable wheel: " in result.out

    def test_works_without_dates(self, slimify: Slimify, server: IndexServer) -> None:
        """Not every index has them."""
        server.files = server.files[:1]
        del server.files[0]["upload-time"]
        result = slimify("history", "greetings")
        assert result.out.startswith("greetings (1 release)\n")
        assert "\n1.0      unknown " in result.out

    def test_points_out_growth(
        self, slimify: Slimify, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Growth has the colour of something that can be better."""
        monkeypatch.setenv("FORCE_COLOR", "1")
        last = slimify("history", "greetings").out.splitlines()[-1]
        start, end = yellow("|").split("|")
        assert start in last
        assert f"larger{end}" in last

    def test_warns_about_a_pattern_without_files(self, slimify: Slimify) -> None:
        """A typing mistake would otherwise go unnoticed."""
        result = slimify("history", "greetings", "--keep", "greetings/mroe.txt")
        assert result.code == 0
        assert "'greetings/mroe.txt' matches no file" in result.err


class TestOutput:
    """The chart and the JSON have the same numbers."""

    def test_draws_a_chart(self, slimify: Slimify) -> None:
        """The table is still printed."""
        result = slimify("history", "greetings", "-o", "size.svg")
        assert "1.1" in result.out
        chart = Path("size.svg").read_text(encoding="utf-8")
        assert chart.startswith("<svg ")
        assert "Wheel size of greetings" in chart

    def test_refuses_another_kind_of_image(
        self, slimify: Slimify, server: IndexServer
    ) -> None:
        """Programs would not open it, and that shows before the downloads."""
        result = slimify("history", "greetings", "-o", "size.png")
        assert result.code == 2
        assert "end its name in .svg, not size.png" in result.err
        assert server.logins == [], "it asked the index first"

    def test_prints_json(self, slimify: Slimify) -> None:
        """A script can draw its own chart."""
        report = json.loads(slimify("history", "greetings", "--json").out)
        assert (report["package"], report["total"]) == ("greetings", 2)
        release = report["releases"][0]
        assert release["released"] == "2026-01-02T12:00:00.500000+00:00"
        assert release["size"] == Path("old", release["wheel"]).stat().st_size
        assert release["new_size"] < release["size"]

    @pytest.mark.parametrize("number", ["0", "-1", "all"])
    def test_refuses_a_wrong_limit(
        self, number: str, slimify: Slimify, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Nothing would be left to show."""
        with pytest.raises(SystemExit) as error:
            slimify("history", "greetings", f"--limit={number}")
        assert error.value.code == 2
        assert "is not a number of releases" in capsys.readouterr().err
