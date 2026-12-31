"""Tests for `slimify compare`."""

import json
from pathlib import Path

import pytest

from slimify import cli
from tests.cli.conftest import Slimify
from tests.demo import build_package, build_wheel

MANY = {f"greetings/data_{n:02}.txt": "x" for n in range(12)}


class TestCompare:
    """`slimify compare` shows what made a wheel grow."""

    def test_shows_what_grew(
        self, wheel: Path, slimify: Slimify, subtests: pytest.Subtests
    ) -> None:
        """The last line has the conclusion, and the rest explains it."""
        new = build_wheel(Path("new"), MANY, "1.1")
        result = slimify("compare", wheel, new)
        assert result.code == 0
        with subtests.test("both wheels"):
            assert "Old: greetings-1.0-py3-none-any.whl (" in result.out
            assert "New: greetings-1.1-py3-none-any.whl (" in result.out
        with subtests.test("kinds"):
            assert "kB  Other files\n" in result.out
        with subtests.test("ten files at most"):
            assert result.out.count("(new)") == 10
            assert "more (use --all)" in result.out
        with subtests.test("every file with --all"):
            assert slimify("compare", wheel, new, "--all").out.count("(new)") == 12
        with subtests.test("conclusion"):
            assert result.out.endswith("%) larger.\n")

    def test_shows_what_shrank(self, wheel: Path, slimify: Slimify) -> None:
        """The order of the wheels decides which one is the old one."""
        result = slimify("compare", build_wheel(Path("new"), MANY), wheel)
        assert "  greetings/data_00.txt (removed)\n" in result.out
        assert result.out.endswith("%) smaller.\n")

    def test_says_when_nothing_changed(self, wheel: Path, slimify: Slimify) -> None:
        """An empty report could also mean that something went wrong."""
        result = slimify("compare", wheel, wheel)
        assert result.out.endswith("\n\nBoth wheels have the same size.\n")

    def test_json_is_complete(
        self, wheel: Path, slimify: Slimify, subtests: pytest.Subtests
    ) -> None:
        """A script can set its own rules for how much is too much."""
        new = build_wheel(Path("new"), MANY)
        report = json.loads(slimify("compare", wheel, new, "--json").out)
        with subtests.test("wheels"):
            assert (report["before"], report["after"]) == (str(wheel), str(new))
        with subtests.test("growth"):
            assert report["growth"] == new.stat().st_size - wheel.stat().st_size
            assert report["growth_percent"] > 0
        with subtests.test("new file"):
            assert len(report["files"]) >= 12
            [file] = [f for f in report["files"] if f["path"] == min(MANY)]
            assert file["size"] is None
            assert file["growth"] == file["new_size"]
        with subtests.test("part"):
            assert report["parts"][0]["kind"] == "data"


class TestWhichWheels:
    """The old wheel can come from an index, and the new one from the project."""

    @pytest.fixture
    def _project(
        self, index: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """Have a release in the index, and a project that builds a larger wheel."""
        build_package(index, "other", 1000)

        def build(_: Path, directory: Path) -> Path:
            return build_package(directory, "other", 1000, code="import json")

        monkeypatch.setattr(cli, "build_wheel", build)
        monkeypatch.chdir(tmp_path)

    @pytest.mark.usefixtures("_project")
    def test_can_be_the_release_and_the_project(self, slimify: Slimify) -> None:
        """This is the question before a release: what will it add?"""
        result = slimify("compare", "--package", "other", "--build")
        assert result.code == 0, result.err
        assert result.out.endswith("larger.\n")

    @pytest.mark.usefixtures("_project")
    def test_can_be_a_release_and_a_file(self, slimify: Slimify) -> None:
        """What is downloaded is always the old one."""
        new = build_package(Path("dist"), "other", 1000, code="import json")
        result = slimify("compare", new, "--package", "other")
        assert result.out.endswith("larger.\n")

    @pytest.mark.usefixtures("_project")
    def test_can_be_a_file_and_the_project(self, slimify: Slimify) -> None:
        """What is built is always the new one."""
        old = build_package(Path("dist"), "other", 1000)
        assert slimify("compare", "--build", old).out.endswith("larger.\n")

    @pytest.mark.parametrize(
        "arguments",
        [
            pytest.param([], id="none"),
            pytest.param(["a.whl"], id="one"),
            pytest.param(["a.whl", "b.whl", "c.whl"], id="three"),
            pytest.param(["a.whl", "b.whl", "--build"], id="two and --build"),
        ],
    )
    def test_are_always_two(self, arguments: list[str], slimify: Slimify) -> None:
        """Otherwise it isn't clear what to compare."""
        result = slimify("compare", *arguments)
        assert result.code == 2
        assert "give an old and a new wheel" in result.err

    def test_can_not_be_one_pattern(self, wheel: Path, slimify: Slimify) -> None:
        """Files have no fixed order, so nobody knows which one is older."""
        build_wheel(wheel.parent, version="1.1")
        result = slimify("compare", "dist/*.whl")
        assert result.code == 2
        assert "matches 2 files" in result.err
