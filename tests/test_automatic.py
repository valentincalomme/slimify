"""Tests for code that goes without a setting, because of the name of a wheel."""

from pathlib import Path

import pytest

from slimify.diagnosis import diagnose_wheel
from slimify.makeup import measure_wheel
from slimify.settings import Override, Settings
from slimify.slimming import slim_wheel
from tests.demo import CORE, build_wheel, read_wheel, retag_wheel, written

MODULE = "greetings/other.py"
SOURCE = """\
import sys

if sys.version_info < (3, 9):
    OLD = "for an old version"
if sys.platform == "win32":
    WINDOWS = "for Windows"
assert sys
"""
METADATA = "Metadata-Version: 2.1\nName: greetings\nRequires-Python: >=3.11\n"


def build(directory: Path, tags: str, source: str = SOURCE) -> Path:
    """Build a wheel with code for an old version and for Windows."""
    extra = {MODULE: source, "greetings-1.0.dist-info/METADATA": METADATA}
    return retag_wheel(build_wheel(directory, extra), tags)


def left_of(wheel: Path, settings: Settings | None = None) -> set[str]:
    """Return which of the three statements are still there after slimming."""
    report = slim_wheel(wheel, wheel.parent / "out", settings)
    source = read_wheel(written(report))[MODULE].decode()
    return {word for word in ("OLD", "WINDOWS", "assert") if word in source}


class TestWithoutSettings:
    """The name of a wheel decides what goes."""

    @pytest.mark.parametrize(
        ("tags", "left"),
        [
            pytest.param("py3-none-any", {"OLD", "WINDOWS"}, id="general"),
            pytest.param("cp313-none-any", {"WINDOWS"}, id="one version"),
            pytest.param("py311-none-any", {"WINDOWS"}, id="a version and later"),
            pytest.param("py3-none-linux_x86_64", {"OLD"}, id="one system"),
            pytest.param("cp313-cp313-linux_x86_64", set(), id="one of each"),
            pytest.param("cp313-cp313-win32", {"WINDOWS"}, id="this system"),
        ],
    )
    def test_code_goes_that_can_not_run(
        self, tmp_path: Path, tags: str, left: set[str]
    ) -> None:
        """`Requires-Python` is no reason, because almost every wheel has it."""
        assert left_of(build(tmp_path, tags)) == {"assert", *left}

    def test_the_report_says_why(
        self, tmp_path: Path, subtests: pytest.Subtests
    ) -> None:
        """Nobody asked for it, so it shouldn't be a surprise."""
        for tags, kinds in {
            "py3-none-any": (),
            "py3-none-win32": ("other-systems",),
            "cp313-cp313-win32": ("other-versions", "other-systems"),
        }.items():
            with subtests.test(tags):
                report = slim_wheel(build(tmp_path, tags))
                assert report.automatic == kinds

    def test_a_file_that_python_can_not_read_is_not_mentioned(
        self, tmp_path: Path, subtests: pytest.Subtests
    ) -> None:
        """Without code for other systems, there is nothing to warn about."""
        for source, skipped in {
            "print 'hello'": [],
            "import os\nprint os.name": [MODULE],
        }.items():
            with subtests.test(source):
                report = slim_wheel(build(tmp_path, "cp313-none-any", source))
                assert [file.path for file in report.skipped] == skipped

    def test_slimming_again_changes_nothing(self, tmp_path: Path) -> None:
        """A file that only the removed code names goes the first time too."""
        source = SOURCE.replace("for an old version", "docs/old.md")
        extra = {MODULE: source, "greetings/docs/old.md": "Text."}
        wheel = retag_wheel(build_wheel(tmp_path, extra), "cp313-none-any")
        once = slim_wheel(wheel, tmp_path / "once")
        assert "greetings/docs/old.md" in {file.path for file in once.removed}
        twice = slim_wheel(written(once), tmp_path / "twice")
        assert written(twice).read_bytes() == written(once).read_bytes()

    def test_diagnose_tries_it_too(self, tmp_path: Path) -> None:
        """It tries everything that slimming would remove."""
        wheel = build(tmp_path, "cp313-none-any", SOURCE.replace("win32", "none"))
        tried = {item.path for item in diagnose_wheel(wheel).tried if item.line}
        assert tried == {MODULE}


class TestSettings:
    """`code` adds to what is automatic, and `none` switches that off."""

    TAGS = "cp313-cp313-linux_x86_64"

    @pytest.mark.parametrize(
        ("code", "left"),
        [
            pytest.param(("asserts",), set(), id="more"),
            pytest.param(("none",), {"OLD", "WINDOWS", "assert"}, id="nothing"),
            pytest.param(("none", "asserts"), {"OLD", "WINDOWS"}, id="only asserts"),
            pytest.param(
                ("none", "other-systems"), {"OLD", "assert"}, id="only one of the two"
            ),
        ],
    )
    def test_for_all_files(
        self, tmp_path: Path, code: tuple[str, ...], left: set[str]
    ) -> None:
        """Whoever asks for more doesn't lose what is automatic."""
        assert left_of(build(tmp_path, self.TAGS), Settings(code=code)) == left

    def test_for_some_files(self, tmp_path: Path, subtests: pytest.Subtests) -> None:
        """An override for these files can switch it off, or leave it as it is."""
        wheel = build(tmp_path, self.TAGS)
        for name, override, left in (
            ("code", Override((MODULE,), code=("none",)), {"OLD", "WINDOWS", "assert"}),
            ("another setting", Override((MODULE,), comments=("all",)), {"assert"}),
        ):
            with subtests.test(name):
                assert left_of(wheel, Settings(overrides=(override,))) == left

    def test_in_the_code_itself(self, tmp_path: Path) -> None:
        """A comment protects a file, whatever the name of the wheel is."""
        wheel = build(tmp_path, self.TAGS, f"# slimify: keep-code\n{SOURCE}")
        assert left_of(wheel) == {"OLD", "WINDOWS", "assert"}


class TestNarrowerWheels:
    """A general wheel needs all of its code, but several wheels would not."""

    # Only for Windows, so a wheel for another system can do without all of it.
    BRANCH = f"import sys\nif sys.platform == 'win32':\n    X = {CORE!r}\n"

    def narrower(self, wheel: Path, settings: Settings | None = None) -> dict[str, int]:
        """Return the savings by what a wheel could be for."""
        return {n.target: n.savings for n in measure_wheel(wheel, settings).narrower}

    def test_are_measured(self, tmp_path: Path) -> None:
        """Each module is measured as in a wheel with such a name."""
        wheel = build(tmp_path, "py3-none-any", self.BRANCH)
        found = self.narrower(wheel)
        assert found.keys() == {"Linux", "macOS"}, "Windows needs this code"
        before = slim_wheel(wheel).new_size
        linux = retag_wheel(wheel, "py3-none-linux_x86_64")
        real = before - slim_wheel(linux).new_size
        # RECORD changes a little too.
        assert found["Linux"] == pytest.approx(real, abs=20)

    def test_do_not_count_what_this_one_can_lose(self, tmp_path: Path) -> None:
        """Slimming this wheel removes it already, so there is nothing to gain."""
        source = self.BRANCH.replace(
            "sys.platform == 'win32'", "sys.version_info < (3, 9)"
        )
        assert self.narrower(build(tmp_path, "cp313-none-any", source)) == {}

    @pytest.mark.parametrize(
        "settings",
        [
            pytest.param(Settings(code=("none",)), id="switched off"),
            pytest.param(Settings(keep=(MODULE,)), id="a file to keep"),
        ],
    )
    def test_follow_the_settings(self, tmp_path: Path, settings: Settings) -> None:
        """Nobody gets advice about code that would stay anyway."""
        wheel = build(tmp_path, "py3-none-any", self.BRANCH)
        assert self.narrower(wheel, settings) == {}

    def test_do_not_exist_for_one_version_and_system(self, tmp_path: Path) -> None:
        """No wheel could be for less than this one."""
        wheel = build(tmp_path, "cp313-cp313-linux_x86_64", self.BRANCH)
        assert self.narrower(wheel) == {}

    def test_need_code_that_can_be_read(self, tmp_path: Path) -> None:
        """Nobody knows what slimming would save in another module."""
        source = f"{self.BRANCH}print 'hello'\n"
        assert self.narrower(build(tmp_path, "py3-none-any", source)) == {}
