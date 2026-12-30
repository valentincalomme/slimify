"""Tests for `slimify check`."""

from pathlib import Path

import pytest

from tests.cli.conftest import Slimify
from tests.demo import build_package


class TestCheck:
    """`slimify check` fails when a wheel is larger than its maintainers want."""

    def test_explains_what_takes_the_space(
        self, wheel: Path, slimify: Slimify, subtests: pytest.Subtests
    ) -> None:
        """That is only of interest when the wheel is too large."""
        command = ("check", wheel, "--keep", "greetings/tests")
        with subtests.test("small enough"):
            result = slimify(*command)
            assert result.code == 0
            assert "Made of" not in result.out
        with subtests.test("too large"):
            result = slimify(*command, "--max-size", "1kB")
            assert result.code == 1
            assert "over the limit of 1.0 kB\n\nMade of:\n" in result.out
            assert "Largest files:" in result.out


class TestCheckTotal:
    """The total with dependencies has a limit of its own."""

    LIMIT = ("--max-total-size", "5kB")

    @pytest.fixture
    def app(self, tmp_path: Path, index: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
        """Build a package with a large dependency, and a small one for an extra."""
        monkeypatch.chdir(tmp_path)
        build_package(index, "large", 9000)
        build_package(index, "small", 10)
        requires = ["large", "small; extra == 'more'"]
        return build_package(tmp_path, "app", 10, requires)

    def test_names_the_large_dependencies(self, app: Path, slimify: Slimify) -> None:
        """The maintainer sees which one to look at, and why it is there."""
        result = slimify("check", app, *self.LIMIT)
        assert result.code == 1
        assert "over the total limit of 5.0 kB" in result.out
        assert "large 1.0, needed by app" in result.out

    def test_can_leave_out_dependencies(
        self, app: Path, slimify: Slimify, subtests: pytest.Subtests
    ) -> None:
        """Some can't be avoided, so counting them doesn't help."""
        options = ("--exclude-dependencies", "large,typo", "--extras", "more")
        result = slimify("check", app, *self.LIMIT, *options)
        with subtests.test("the rest is small enough"):
            assert result.code == 0
            assert "with the dependencies that count): ok" in result.out
        with subtests.test("a name that doesn't occur is reported"):
            assert "Not among the dependencies here: typo" in result.out

    def test_can_count_only_some_dependencies(
        self, app: Path, slimify: Slimify, subtests: pytest.Subtests
    ) -> None:
        """What doesn't count is still shown, with its name."""
        settings = 'max-total-size = "1kB"\ninclude-dependencies = "small"\n'
        Path("slimify.toml").write_text(settings, encoding="utf-8")
        result = slimify("check", app, "--extras", "more")
        assert result.code == 1
        with subtests.test("total"):
            assert "Without the 1 that you don't count, it is" in result.out
        with subtests.test("dependency"):
            assert "large 1.0, needed by app (not counted)" in result.out

    def test_needs_a_limit(self, app: Path, slimify: Slimify) -> None:
        """Without one, nothing has to be looked up."""
        result = slimify("check", app)
        assert result.code == 0
        assert "with dependencies" not in result.out
