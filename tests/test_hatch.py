"""Tests for the build hook, with the real Hatchling."""

from pathlib import Path

import pytest
from hatchling.builders.sdist import SdistBuilder
from hatchling.builders.wheel import WheelBuilder

from tests.demo import FILES, read_wheel

HOOK = "[tool.hatch.build.targets.wheel.hooks.slimify]"
TESTS = "greetings/tests/test_core.py"


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """Write a project that uses the hook, and has its tests inside the package."""
    for name, text in FILES.items():
        if name.startswith("greetings/"):
            path = tmp_path / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
    write_settings(tmp_path, HOOK)
    return tmp_path


def write_settings(project: Path, *lines: str) -> None:
    """Write pyproject.toml, with these lines at the end."""
    start = ["[project]", 'name = "greetings"', 'version = "1.0"']
    text = "\n".join([*start, *lines])
    (project / "pyproject.toml").write_text(text, encoding="utf-8")


def build(project: Path, version: str = "standard") -> Path:
    """Build a wheel as Hatchling does it for pip and uv."""
    [wheel] = WheelBuilder(str(project)).build(
        directory=str(project / "dist"), versions=[version]
    )
    return Path(wheel)


class TestBuilding:
    """The hook does the same as `slimify slim --in-place` after the build."""

    def test_slims_the_wheel(
        self,
        project: Path,
        capsys: pytest.CaptureFixture[str],
        subtests: pytest.Subtests,
    ) -> None:
        """Nobody has to remember a second command."""
        wheel = build(project)
        output = capsys.readouterr()
        with subtests.test("the tests are gone"):
            assert TESTS not in read_wheel(wheel)
        with subtests.test("the code is still there"):
            assert "greetings/core.py" in read_wheel(wheel)
        with subtests.test("the build shows what was removed"):
            assert TESTS in output.err
        with subtests.test("standard output is left to the program that builds"):
            assert output.out == ""
        with subtests.test("nothing else is left behind"):
            assert list(wheel.parent.iterdir()) == [wheel]

    def test_uses_the_settings_of_the_project(self, project: Path) -> None:
        """The command and the hook read the same place, so they always agree."""
        write_settings(project, HOOK, "[tool.slimify]", 'comments = "all"')
        core = read_wheel(build(project))["greetings/core.py"]
        assert b"always UTF-8" not in core

    def test_can_be_turned_off(
        self, project: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """That is how to get the original, to compare the slimmed wheel with."""
        monkeypatch.setenv("HATCH_BUILD_NO_HOOKS", "true")
        assert TESTS in read_wheel(build(project))


class TestLeavingAlone:
    """Only a wheel that people download has to be small."""

    def test_editable_installations(
        self, project: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """These point to the source, which has to stay as it is."""
        # Otherwise, Hatchling needs another package for this.
        write_settings(project, "[tool.hatch.build]", 'dev-mode-dirs = ["."]', HOOK)
        build(project, "editable")
        assert capsys.readouterr().err == "", "slimify did something"

    def test_source_distributions(self, project: Path) -> None:
        """A hook for all targets also runs for the sdist, where tests belong."""
        write_settings(project, "[tool.hatch.build.hooks.slimify]")
        [sdist] = SdistBuilder(str(project)).build(directory=str(project / "dist"))
        assert Path(sdist).exists()
        assert TESTS not in read_wheel(build(project)), "the wheel was not slimmed"


class TestProblems:
    """A build that goes on would publish a wheel that nobody slimmed."""

    @pytest.mark.parametrize(
        ("lines", "message"),
        [
            pytest.param(
                [HOOK, "[tool.slimify]", 'comments = "some"'],
                "pyproject.toml: comments",
                id="mistake in the settings",
            ),
            pytest.param(
                [HOOK, 'comments = "all"'],
                "put comments in [tool.slimify] instead",
                id="settings in the table of the hook",
            ),
        ],
    )
    def test_stop_the_build(
        self,
        project: Path,
        lines: list[str],
        message: str,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """The message says what to change, and no wheel is left to upload."""
        write_settings(project, *lines)
        with pytest.raises(SystemExit) as error:
            build(project)
        assert error.value.code == 1
        # Older versions of Hatchling print their part to standard output.
        assert message in "".join(capsys.readouterr())
        assert list((project / "dist").iterdir()) == [], "a wheel was left behind"

    def test_options_of_hatch_are_fine(self, project: Path) -> None:
        """Hatchling has a few options for every hook."""
        write_settings(project, HOOK, 'dependencies = ["slimify"]')
        assert TESTS not in read_wheel(build(project))
