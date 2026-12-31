"""Tests for `slimify diagnose`."""

import json
from pathlib import Path

import pytest

from tests.cli.conftest import Slimify
from tests.demo import build_wheel


class TestDiagnose:
    """`slimify diagnose` finds what a package breaks without."""

    @pytest.fixture
    def reader(self, tmp_path: Path) -> Path:
        """Build a wheel in which one module needs two docstrings of another."""
        many = "\n".join(f'def f{n}():\n    """Text {n}."""' for n in range(2))
        reader = "from greetings import many\n[f(many) for f in [lambda m: 0]]\n"
        reader += "for n in range(2): getattr(many, f'f{n}').__doc__[0]"
        files = {"greetings/many.py": many, "greetings/reader.py": reader}
        return build_wheel(tmp_path / "dist", files)

    def test_groups_what_is_needed_with_a_tip(
        self, reader: Path, slimify: Slimify, subtests: pytest.Subtests
    ) -> None:
        """One change in that place solves all of it."""
        result = slimify("diagnose", reader, "--docstrings", "all")
        assert result.code == 0
        with subtests.test("group"):
            assert result.out.count("needs 2 docstrings:") == 1
        with subtests.test("tip"):
            assert "Tip: allow for a missing docstring" in result.out

    def test_json_lists_each_need(self, reader: Path, slimify: Slimify) -> None:
        """A script gets them one by one, with the place that needs it."""
        result = slimify("diagnose", reader, "--docstrings", "all", "--json")
        assert result.code == 0
        needs = json.loads(result.out)["needs"]
        assert len(needs) == 2
        assert needs[0]["kind"] == "docstring"
        assert needs[0]["problem"]["path"] == "greetings/reader.py"

    def test_never_replaces_the_original(self, reader: Path, slimify: Slimify) -> None:
        """Diagnosing is for looking, so it has no --in-place."""
        before = reader.read_bytes()
        result = slimify("diagnose", reader, "-o", reader.parent)
        assert result.code == 2
        assert "would replace" in result.err
        assert reader.read_bytes() == before, "the wheel was replaced"

    def test_takes_one_wheel(self, reader: Path, slimify: Slimify) -> None:
        """The report is about a single package."""
        (reader.parent / "other.whl").write_bytes(reader.read_bytes())
        result = slimify("diagnose", reader.parent / "*.whl")
        assert result.code == 2
        assert "matches 2 files" in result.err

    def test_refuses_a_command_that_always_fails(
        self, reader: Path, slimify: Slimify
    ) -> None:
        """It can't tell a good wheel from a bad one."""
        result = slimify("diagnose", reader, "--command", "exit 3")
        assert result.code == 2
        assert "already fails with the original wheel" in result.err

    def test_says_when_nothing_is_needed(
        self, tmp_path: Path, slimify: Slimify, subtests: pytest.Subtests
    ) -> None:
        """Then everything can go, as far as slimify can see."""
        wheel = build_wheel(tmp_path, {"greetings/broken.py": "import not_installed"})
        result = slimify("diagnose", wheel, "--comments", "all")
        assert result.code == 0
        with subtests.test("conclusion"):
            assert "Nothing breaks." in result.out
        with subtests.test("what it couldn't see"):
            message = "can't be imported here:\n  greetings.broken"
            assert message in result.out
