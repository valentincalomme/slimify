"""Tests for writing smaller wheels."""

import csv
import zipfile
import zlib
from dataclasses import replace
from pathlib import Path

import pytest

from slimify import slimming
from slimify.inspection import InvalidWheelError
from slimify.settings import Override, Settings
from slimify.slimming import slim_wheel
from tests.demo import WHEEL_NAME, build_wheel, digest, read_wheel

RECORD = "greetings-1.0.dist-info/RECORD"
TESTS = {
    "greetings/tests/__init__.py",
    "greetings/tests/names.csv",
    "greetings/tests/test_core.py",
}
EVERYTHING = Settings(comments=("all",), docstrings=("all",))


def record_of(wheel: Path) -> dict[str, tuple[str, str]]:
    """Return the hash and size of each file, according to the wheel."""
    rows = csv.reader(read_wheel(wheel)[RECORD].decode().splitlines())
    return {path: (hashed, size) for path, hashed, size in rows}


def test_removes_only_files_by_default(tmp_path: Path) -> None:
    """Tests go, and every other file is the same to the byte."""
    wheel = build_wheel(tmp_path)
    report = slim_wheel(wheel, tmp_path / "out")
    assert report.output is not None
    assert report.output == tmp_path / "out" / WHEEL_NAME
    before, after = read_wheel(wheel), read_wheel(report.output)
    assert before.keys() - after.keys() == TESTS
    assert {file.path for file in report.removed} == TESTS
    assert all(after[path] == before[path] for path in after if path != RECORD)
    assert report.changed == ()


@pytest.mark.parametrize("comments", [(), ("directives", "todos"), ("all",)])
@pytest.mark.parametrize("docstrings", [(), ("sections", "doctests"), ("all",)])
def test_wheel_is_smaller_and_complete(
    tmp_path: Path, comments: tuple[str, ...], docstrings: tuple[str, ...]
) -> None:
    """Whatever the settings, RECORD matches the files, which installers check."""
    wheel = build_wheel(tmp_path)
    settings = Settings(comments=comments, docstrings=docstrings)
    report = slim_wheel(wheel, tmp_path / "out", settings)
    assert report.output is not None
    assert report.size == wheel.stat().st_size
    assert report.new_size == report.output.stat().st_size < report.size
    assert report.skipped == ()

    files = read_wheel(report.output)
    record = record_of(report.output)
    assert record.pop(RECORD) == ("", "")
    del files[RECORD]
    assert record == {
        path: (f"sha256={digest(data)}", str(len(data))) for path, data in files.items()
    }


def test_each_setting_saves_more(tmp_path: Path) -> None:
    """Going further is worth something."""
    wheel = build_wheel(tmp_path)
    sizes = [
        slim_wheel(
            wheel, None, Settings(comments=comments, docstrings=docstrings)
        ).new_size
        for comments, docstrings in [
            ((), ()),
            (("all",), ()),
            (("all",), ("sections",)),
            (("all",), ("all",)),
        ]
    ]
    assert sizes == sorted(set(sizes), reverse=True)


def test_removes_comments_and_docstrings(tmp_path: Path) -> None:
    """The settings reach the code."""
    report = slim_wheel(build_wheel(tmp_path), tmp_path / "out", EVERYTHING)
    assert report.output is not None
    files = read_wheel(report.output)
    core = files["greetings/core.py"].decode()
    assert "Copyright" in core
    assert "translators" not in core
    assert "Greet someone" not in core
    assert '"""Print a greeting."""' in files["greetings/cli.py"].decode()
    assert {file.path for file in report.changed} == {
        "greetings/__init__.py",
        "greetings/cli.py",
        "greetings/core.py",
    }


def test_kinds_of_modules(tmp_path: Path) -> None:
    """Where a module is in the wheel decides which scopes it is in."""
    source = '"""Doc."""\nx = 1\n'
    names = ["greetings/_a.py", "greetings/b.py", "greetings/_c/__init__.py"]
    wheel = build_wheel(tmp_path, dict.fromkeys(names, source))
    report = slim_wheel(wheel, None, Settings(docstrings=("private-modules:all",)))
    changed = {file.path for file in report.changed}
    assert changed == {"greetings/_a.py", "greetings/_c/__init__.py"}


class TestOverrides:
    """Settings for some files, next to those for the whole wheel."""

    CORE = "greetings/core.py"

    def test_protect_one_module(self, tmp_path: Path) -> None:
        """It stays the same to the byte, while the others are slimmed."""
        wheel = build_wheel(tmp_path)
        settings = replace(
            EVERYTHING,
            overrides=(Override(files=(self.CORE,), comments=(), docstrings=()),),
        )
        report = slim_wheel(wheel, tmp_path / "out", settings)
        assert report.output is not None
        before, after = read_wheel(wheel), read_wheel(report.output)
        assert after[self.CORE] == before[self.CORE]
        changed = {file.path for file in report.changed}
        assert changed == {"greetings/__init__.py", "greetings/cli.py"}

    def test_slim_one_module(self, tmp_path: Path) -> None:
        """Without general settings, the rest of the code stays as it is."""
        override = Override(files=(self.CORE,), comments=("all",))
        settings = Settings(overrides=(override,))
        report = slim_wheel(build_wheel(tmp_path), None, settings)
        assert [file.path for file in report.changed] == [self.CORE]

    def test_keep_wins(self, tmp_path: Path) -> None:
        """A file that is kept never changes, whatever else is asked for."""
        override = Override(files=("greetings",), comments=("all",))
        settings = Settings(keep=(self.CORE,), overrides=(override,))
        report = slim_wheel(build_wheel(tmp_path), None, settings)
        changed = {file.path for file in report.changed}
        assert changed == {"greetings/cli.py"}

    def test_report_who_reads_docstrings(self, tmp_path: Path) -> None:
        """A module can read docstrings that go elsewhere, so its own don't matter."""
        reader = "from greetings.core import greet\nTEXT = greet.__doc__\n"
        wheel = build_wheel(tmp_path, {"greetings/reader.py": reader})
        override = Override(files=(self.CORE,), docstrings=("all",))
        report = slim_wheel(wheel, None, Settings(overrides=(override,)))
        assert report.reads_docstrings == ("greetings/reader.py",)


def test_dry_run_writes_nothing(tmp_path: Path) -> None:
    """The numbers are those of a real run."""
    wheel = build_wheel(tmp_path / "dist")
    before = wheel.read_bytes()
    dry = slim_wheel(wheel, None, EVERYTHING)
    assert dry.output is None
    assert wheel.read_bytes() == before
    assert [path.name for path in tmp_path.rglob("*")] == ["dist", WHEEL_NAME]
    real = slim_wheel(wheel, tmp_path / "out", EVERYTHING)
    assert (dry.new_size, dry.removed, dry.changed) == (
        real.new_size,
        real.removed,
        real.changed,
    )


def test_replaces_the_wheel_in_place(tmp_path: Path) -> None:
    """The directory holds the new wheel only, and slimming again does nothing."""
    wheel = build_wheel(tmp_path)
    report = slim_wheel(wheel, tmp_path, EVERYTHING)
    assert list(tmp_path.iterdir()) == [wheel]
    assert wheel.stat().st_size == report.new_size

    slimmed = wheel.read_bytes()
    again = slim_wheel(wheel, tmp_path, EVERYTHING)
    assert again.savings == 0
    assert wheel.read_bytes() == slimmed


def test_same_input_gives_same_output(tmp_path: Path) -> None:
    """Builds stay reproducible: order, times and permissions come from the wheel."""
    wheel = build_wheel(tmp_path)
    outputs = [slim_wheel(wheel, tmp_path / n, EVERYTHING).output for n in "ab"]
    assert outputs[0] is not None
    assert outputs[1] is not None
    assert outputs[0].read_bytes() == outputs[1].read_bytes()
    with zipfile.ZipFile(wheel) as old, zipfile.ZipFile(outputs[0]) as new:
        kept = [info for info in old.infolist() if info.filename not in TESTS]
        for one, other in zip(kept, new.infolist(), strict=True):
            assert one.filename == other.filename
            assert one.date_time == other.date_time
            assert one.external_attr == other.external_attr


def test_wheel_without_anything_to_remove_is_copied(tmp_path: Path) -> None:
    """A tidy wheel stays the same to the byte."""
    clean = slim_wheel(build_wheel(tmp_path), tmp_path / "clean").output
    assert clean is not None
    report = slim_wheel(clean, tmp_path / "out")
    assert report.output is not None
    assert report.output.read_bytes() == clean.read_bytes()
    assert (report.savings, report.removed) == (0, ())


def test_keep_protects_files(tmp_path: Path) -> None:
    """What is kept is not removed, nor what it needs, and it is not edited."""
    settings = Settings(
        comments=("all",), keep=("greetings/tests/test_core.py", "greetings/cli.py")
    )
    wheel = build_wheel(tmp_path)
    report = slim_wheel(wheel, tmp_path / "out", settings)
    assert report.output is not None
    before, after = read_wheel(wheel), read_wheel(report.output)
    # The data that a kept test may read stays with it.
    assert before.keys() == after.keys()
    assert after["greetings/cli.py"] == before["greetings/cli.py"]
    assert after["greetings/core.py"] != before["greetings/core.py"]


@pytest.mark.parametrize("pattern", ["greetings/w*", "greetings/words.json", "*.json"])
def test_remove_takes_extra_files(tmp_path: Path, pattern: str) -> None:
    """The user knows best, also when the code mentions the file."""
    settings = Settings(remove=(pattern,))
    report = slim_wheel(build_wheel(tmp_path), None, settings)
    assert {file.path for file in report.removed} == TESTS | {"greetings/words.json"}


def test_remove_can_not_take_metadata(tmp_path: Path) -> None:
    """Without its metadata, a wheel can't be installed."""
    report = slim_wheel(
        build_wheel(tmp_path), tmp_path / "out", Settings(remove=("*",))
    )
    assert report.output is not None
    assert {path.split("/")[0] for path in read_wheel(report.output)} == {
        "greetings-1.0.dist-info"
    }


def test_directory_pattern(tmp_path: Path) -> None:
    """The name of a directory covers what is in it."""
    report = slim_wheel(
        build_wheel(tmp_path), None, Settings(keep=("greetings/tests",))
    )
    assert report.removed == ()


def test_code_that_can_not_be_parsed_is_left_alone(tmp_path: Path) -> None:
    """Such a file is reported, and does not stop the rest."""
    old = b"print 'hello'  # note\n"
    wheel = build_wheel(tmp_path, {"greetings/old.py": old})
    report = slim_wheel(wheel, tmp_path / "out", EVERYTHING)
    assert report.output is not None
    assert [file.path for file in report.skipped] == ["greetings/old.py"]
    assert read_wheel(report.output)["greetings/old.py"] == old


def test_warns_about_code_that_reads_docstrings(tmp_path: Path) -> None:
    """Only when docstrings change."""
    wheel = build_wheel(tmp_path, {"greetings/odd.py": "print(len.__doc__)\n"})
    assert slim_wheel(wheel, None, EVERYTHING).reads_docstrings == ("greetings/odd.py",)
    comments = Settings(comments=("all",))
    assert slim_wheel(wheel, None, comments).reads_docstrings == ()


@pytest.mark.parametrize(
    ("extra", "message"),
    [
        ({f"{RECORD}.jws": "{}"}, "signed"),
        ({"other-1.0.dist-info/RECORD": ""}, "one RECORD"),
    ],
)
def test_refuses_wheels_that_can_not_be_rewritten(
    tmp_path: Path, extra: dict[str, str], message: str
) -> None:
    """The original is still there, and nothing else is left behind."""
    wheel = build_wheel(tmp_path, extra)
    before = wheel.read_bytes()
    with pytest.raises(InvalidWheelError, match=message):
        slim_wheel(wheel, tmp_path, EVERYTHING)
    assert wheel.read_bytes() == before
    assert list(tmp_path.iterdir()) == [wheel]


def test_highest_level_is_not_always_the_best(monkeypatch: pytest.MonkeyPatch) -> None:
    """With zlib-ng, a small file can be larger at the highest level."""
    real = zlib.compressobj

    def worse(level: int, *, wbits: int) -> object:
        return real(0 if level == 9 else level, wbits=wbits)

    data = b"x" * 1000
    assert slimming._best_level(data) == 9
    monkeypatch.setattr(slimming.zlib, "compressobj", worse)
    assert slimming._best_level(data) == 6


def test_makes_the_output_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Also when it is in another one that doesn't exist, and nothing else is left."""
    wheel = build_wheel(tmp_path / "dist")
    current = tmp_path / "current"
    current.mkdir()
    monkeypatch.chdir(current)
    report = slim_wheel(wheel, tmp_path / "a" / "b")
    assert report.output == tmp_path / "a" / "b" / WHEEL_NAME
    assert [path.name for path in (tmp_path / "a" / "b").iterdir()] == [WHEEL_NAME]
    assert list(current.iterdir()) == []


def test_files_are_stored_well(tmp_path: Path) -> None:
    """An empty file can't get smaller, and all others are compressed as well as can."""
    wheel = build_wheel(tmp_path, {"greetings/long.txt": "abcd efgh " * 5000})
    report = slim_wheel(wheel, tmp_path / "out")
    assert report.output is not None
    with zipfile.ZipFile(report.output) as archive:
        for info in archive.infolist():
            data = archive.read(info)
            method = zipfile.ZIP_DEFLATED if data else zipfile.ZIP_STORED
            assert info.compress_type == method
            if data:
                sizes = []
                for level in (6, 9):
                    compressor = zlib.compressobj(level, wbits=-15)
                    size = len(compressor.compress(data) + compressor.flush())
                    sizes.append(size)
                assert info.compress_size == min(sizes)


def test_record_keeps_its_notation(tmp_path: Path) -> None:
    """Names with a comma or a line ending are quoted, and lines end the same way."""
    names = ["greetings/a,b.py", 'greetings/"c".py', "greetings/d\r\ne.txt"]
    wheel = build_wheel(tmp_path, dict.fromkeys(names, "x = 1  # note\n"))
    report = slim_wheel(wheel, tmp_path / "out", EVERYTHING)
    assert report.output is not None
    record = read_wheel(report.output)[RECORD]
    short = b"x = 1\n"
    assert f'"greetings/a,b.py",sha256={digest(short)},6\n'.encode() in record
    assert b'"greetings/d\r\ne.txt",sha256=' in record
    assert record.count(b"\r") == 1


@pytest.mark.parametrize("code", ["inspect.getdoc(x)", "x.__doc__"])
def test_ways_to_read_docstrings(tmp_path: Path, code: str) -> None:
    """Both need the docstrings of other objects."""
    wheel = build_wheel(tmp_path, {"greetings/odd.py": code})
    report = slim_wheel(wheel, None, EVERYTHING)
    assert report.reads_docstrings == ("greetings/odd.py",)
