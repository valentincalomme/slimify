"""Tests for `slimify skill`, which writes instructions for coding agents."""

from pathlib import Path

import pytest

from slimify._skill import SKILL
from tests.cli.conftest import Slimify

SHARED = Path(".agents/skills/slimify/SKILL.md")
CLAUDE = Path(".claude/skills/slimify/SKILL.md")


@pytest.fixture(autouse=True)
def _project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Work in an empty directory."""
    monkeypatch.chdir(tmp_path)


class TestSkill:
    """The instructions end up in the project, and nothing else gets lost."""

    def test_writes_the_same_file_for_all_agents(self, slimify: Slimify) -> None:
        """It names the files, because people have to commit them."""
        result = slimify("skill")
        assert result.code == 0
        assert result.out == f"Written to {SHARED}\nWritten to {CLAUDE}\n"
        assert SHARED.read_bytes() == CLAUDE.read_bytes() == SKILL.read_bytes()

    def test_replaces_what_an_earlier_version_wrote(self, slimify: Slimify) -> None:
        """People run it again after an update."""
        slimify("skill")
        SHARED.write_bytes(SKILL.read_bytes() + b"Old advice")
        assert slimify("skill").code == 0
        assert SHARED.read_bytes() == SKILL.read_bytes()

    def test_can_check_that_they_are_up_to_date(
        self, slimify: Slimify, subtests: pytest.Subtests
    ) -> None:
        """An update of slimify doesn't change the files in a project."""
        with subtests.test("nobody wrote them yet"):
            result = slimify("skill", "--check")
            assert result.code == 1
            assert f"{SHARED} is missing or outdated" in result.out
            assert not SHARED.exists(), "checking wrote a file"
        slimify("skill")
        with subtests.test("they are new"):
            result = slimify("skill", "--check")
            assert result.code == 0
            assert result.out == "The instructions are up to date\n"
        CLAUDE.write_bytes(SKILL.read_bytes().replace(b"\n", b"\r\n"))
        with subtests.test("git changed the line endings"):
            assert slimify("skill", "--check").code == 0
        CLAUDE.write_bytes(SKILL.read_bytes() + b"Old advice")
        with subtests.test("another version wrote one of them"):
            result = slimify("skill", "--check")
            assert result.code == 1
            assert f"{CLAUDE} is missing or outdated" in result.out
            assert str(SHARED) not in result.out

    def test_leaves_instructions_of_your_own_alone(self, slimify: Slimify) -> None:
        """Nothing is written at all, so that both directories say the same."""
        CLAUDE.parent.mkdir(parents=True)
        CLAUDE.write_text("My own advice", encoding="utf-8")
        result = slimify("skill")
        assert result.code == 2
        assert f"{CLAUDE} was not written by slimify" in result.err
        assert CLAUDE.read_text(encoding="utf-8") == "My own advice"
        assert not SHARED.exists(), "the other file was written"

    def test_does_not_write_through_a_link(
        self, tmp_path: Path, slimify: Slimify
    ) -> None:
        """Library Skills links to the installed package, which has to stay as it is."""
        package = tmp_path / "package"
        package.mkdir()
        old = SKILL.read_bytes() + b"Older version"
        (package / "SKILL.md").write_bytes(old)
        SHARED.parent.parent.mkdir(parents=True)
        try:
            SHARED.parent.symlink_to(package, target_is_directory=True)
        except OSError:
            pytest.skip("Windows only lets some users make links")
        assert slimify("skill").code == 2
        assert (package / "SKILL.md").read_bytes() == old
