"""Tests for comparing the sizes of two versions of a wheel."""

import random
from pathlib import Path

import pytest

from slimify.comparison import FileChange, compare_wheels
from slimify.inspection import Category, InvalidWheelError
from slimify.makeup import Kind
from slimify.settings import Settings
from tests.demo import build_wheel

# Random, so that compressing them saves nothing and each size is easy to predict.
NOISE = random.Random(0).randbytes(4000)
MODULE = "\n".join(f"name_{n} = {n * 7919}" for n in range(200))


class TestDifferences:
    """The report says which kinds of content and which files matter."""

    def test_add_up_to_the_growth_of_the_wheel(
        self, tmp_path: Path, subtests: pytest.Subtests
    ) -> None:
        """Nothing is missing, so nobody has to look for the rest elsewhere."""
        old = build_wheel(tmp_path, {"greetings/more.py": MODULE})
        new = build_wheel(tmp_path, {"greetings/noise.bin": NOISE}, "1.1")
        comparison = compare_wheels(old, new)
        growth = new.stat().st_size - old.stat().st_size
        with subtests.test("wheel"):
            assert comparison.growth == growth
            expected = 100 * growth / old.stat().st_size
            assert comparison.growth_percent == pytest.approx(expected)
        with subtests.test("kinds"):
            assert sum(part.growth for part in comparison.parts) == growth
        with subtests.test("files"):
            # The end of the zip file has the same size in both wheels.
            assert sum(file.growth for file in comparison.files) == growth

    def test_come_with_the_largest_first(
        self, tmp_path: Path, subtests: pytest.Subtests
    ) -> None:
        """Whether it grew or shrank, the largest difference explains the most."""
        old = build_wheel(
            tmp_path,
            {
                "greetings/gone.bin": NOISE,
                "greetings/data.bin": NOISE[:1000],
                "greetings/same.bin": NOISE,
            },
        )
        new = build_wheel(
            tmp_path,
            {
                "greetings/more.bin": NOISE[:3000],
                "greetings/data.bin": NOISE[:3000],
                "greetings/same.bin": NOISE,
            },
            "1.1",
        )
        gone, more, data, *rest = compare_wheels(old, new).files
        with subtests.test("removed"):
            assert (gone.path, gone.new_size) == ("greetings/gone.bin", None)
            assert gone.growth < -4000
        with subtests.test("new"):
            assert (more.path, more.size) == ("greetings/more.bin", None)
            assert more.growth > 3000
        with subtests.test("changed"):
            assert (data.path, data.growth) == ("greetings/data.bin", 2000)
        with subtests.test("a file with the same size is left out"):
            assert "greetings/same.bin" not in {file.path for file in rest}

    def test_use_the_settings_for_what_is_unnecessary(self, tmp_path: Path) -> None:
        """The kinds are those of `slimify inspect`, with the same settings."""
        old = build_wheel(tmp_path)
        new = build_wheel(tmp_path, {"greetings/noise.bin": NOISE}, "1.1")
        for settings, kind in [
            (None, Kind.DATA),
            (Settings(remove=("*.bin",)), Category.CHOSEN),
        ]:
            assert compare_wheels(old, new, settings).parts[0].kind is kind

    def test_are_none_for_the_same_wheel(self, tmp_path: Path) -> None:
        """Only what is different is worth reading."""
        wheel = build_wheel(tmp_path)
        comparison = compare_wheels(wheel, wheel)
        assert (comparison.growth, comparison.parts, comparison.files) == (0, (), ())


class TestVersions:
    """The version is in the name of a directory, and that is no difference."""

    def test_do_not_make_the_metadata_look_new(self, tmp_path: Path) -> None:
        """Every release would seem to replace all of these files."""
        old = build_wheel(tmp_path, {"greetings-1.0.data/data/a.txt": "a"})
        metadata = {
            "greetings-1.10.data/data/a.txt": "a",
            "greetings-1.0.dist-info/METADATA": "Name: greetings\n" * 100,
        }
        new = build_wheel(tmp_path, metadata, "1.10")
        files = {file.path: file for file in compare_wheels(old, new).files}
        assert files.keys() >= {"greetings-1.10.dist-info/METADATA"}
        assert [f for f in files.values() if None in {f.size, f.new_size}] == []

    def test_with_the_same_length_change_nothing(self, tmp_path: Path) -> None:
        """Then even the paths take the same space."""
        old, new = build_wheel(tmp_path), build_wheel(tmp_path, version="1.1")
        files = compare_wheels(old, new).files
        # The hashes in RECORD are other text, which can compress differently.
        assert {file.path for file in files} <= {"greetings-1.1.dist-info/RECORD"}


def test_a_new_file_grows_from_nothing() -> None:
    """A size that doesn't exist counts as zero."""
    assert FileChange("a", None, 5).growth == 5
    assert FileChange("a", 5, None).growth == -5


@pytest.mark.parametrize("broken", [0, 1], ids=["old", "new"])
def test_says_which_wheel_is_broken(tmp_path: Path, broken: int) -> None:
    """There are two, so "not a readable wheel" alone would not help."""
    old, new = wheels = [build_wheel(tmp_path / name) for name in ("old", "new")]
    wheels[broken].write_text("not a zip file")
    with pytest.raises(InvalidWheelError) as caught:
        compare_wheels(old, new)
    assert str(caught.value).startswith(f"{wheels[broken]}: not a readable wheel")
