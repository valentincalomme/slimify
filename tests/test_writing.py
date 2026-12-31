"""Tests for the wheel that slimming writes."""

import csv
import zipfile
import zlib
from collections.abc import Iterator
from contextlib import closing
from dataclasses import replace
from pathlib import Path

import pytest

from slimify import _compression
from slimify._compression import compress
from slimify.inspection import InvalidWheelError
from slimify.settings import Settings
from slimify.slimming import slim_wheel
from tests.demo import RECORD, WHEEL_NAME, build_wheel, digest, read_wheel, written

EVERYTHING = Settings(comments=("all",), docstrings=("all",))


def record_of(wheel: Path) -> dict[str, tuple[str, str]]:
    """Return the hash and size of each file, according to the wheel."""
    rows = csv.reader(read_wheel(wheel)[RECORD].decode().splitlines())
    return {path: (hashed, size) for path, hashed, size in rows}


def compressed_size(data: bytes, level: int) -> int:
    """Return how much space this takes in a zip file, without the headers."""
    compressor = zlib.compressobj(level, wbits=-15)
    return len(compressor.compress(data) + compressor.flush())


class TestWritingTheWheel:
    """The new wheel can be installed, and replaces nothing by accident."""

    @pytest.mark.parametrize(
        "comments",
        [
            pytest.param((), id="comments stay"),
            pytest.param(("directives", "todos"), id="some comments go"),
            pytest.param(("all",), id="comments go"),
        ],
    )
    @pytest.mark.parametrize(
        "docstrings",
        [
            pytest.param((), id="docstrings stay"),
            pytest.param(("sections", "doctests"), id="docstrings are trimmed"),
            pytest.param(("all",), id="docstrings go"),
        ],
    )
    def test_is_smaller_and_complete(
        self,
        tmp_path: Path,
        comments: tuple[str, ...],
        docstrings: tuple[str, ...],
        subtests: pytest.Subtests,
    ) -> None:
        """Whatever the settings, RECORD matches the files, which installers check."""
        wheel = build_wheel(tmp_path)
        settings = Settings(comments=comments, docstrings=docstrings)
        report = slim_wheel(wheel, tmp_path / "out", settings)
        files = read_wheel(written(report))
        with subtests.test("the report has the real sizes"):
            assert report.size == wheel.stat().st_size
            assert report.new_size == written(report).stat().st_size
        with subtests.test("smaller"):
            assert report.new_size < report.size
        with subtests.test("no module was skipped"):
            assert report.skipped == ()
        with subtests.test("installers accept RECORD"):
            assert record_of(written(report)) == {
                path: (f"sha256={digest(data)}", str(len(data)))
                for path, data in files.items()
            } | {RECORD: ("", "")}

    def test_record_keeps_its_notation(
        self, tmp_path: Path, subtests: pytest.Subtests
    ) -> None:
        """Names with special characters are quoted, or installers misread the file."""
        names = ["greetings/a,b.py", 'greetings/"c".py', "greetings/d\r\ne.txt"]
        wheel = build_wheel(tmp_path, dict.fromkeys(names, "x = 1  # note\n"))
        report = slim_wheel(wheel, tmp_path / "out", EVERYTHING)
        record = read_wheel(written(report))[RECORD]
        short = b"x = 1\n"
        with subtests.test("a comma"):
            line = f'"greetings/a,b.py",sha256={digest(short)},6\n'
            assert line.encode() in record
        with subtests.test("a line ending"):
            assert b'"greetings/d\r\ne.txt",sha256=' in record
        with subtests.test("lines end in the same way as before"):
            assert record.count(b"\r") == 1

    def test_same_input_gives_same_output(
        self, tmp_path: Path, subtests: pytest.Subtests
    ) -> None:
        """Builds stay reproducible, because everything comes from the original."""
        wheel = build_wheel(tmp_path)
        one, other = (
            written(slim_wheel(wheel, tmp_path / name, EVERYTHING)) for name in "ab"
        )
        with subtests.test("slimming twice"):
            assert one.read_bytes() == other.read_bytes(), "the wheels differ"

        def details(path: Path) -> list[tuple[object, ...]]:
            with zipfile.ZipFile(path) as archive:
                return [
                    (info.filename, info.date_time, info.external_attr)
                    for info in archive.infolist()
                    if not info.filename.startswith("greetings/tests/")
                ]

        with subtests.test("order, times and permissions of the files"):
            assert details(one) == details(wheel)

    def test_makes_the_output_directory(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, subtests: pytest.Subtests
    ) -> None:
        """The folder that it is in may not exist either."""
        wheel = build_wheel(tmp_path / "dist")
        current = tmp_path / "current"
        current.mkdir()
        monkeypatch.chdir(current)
        output = tmp_path / "a" / "b"
        report = slim_wheel(wheel, output)
        with subtests.test("the wheel is in it"):
            assert report.output == output / WHEEL_NAME
        with subtests.test("nothing else is"):
            assert [path.name for path in output.iterdir()] == [WHEEL_NAME]
        with subtests.test("nothing is left in the current directory"):
            assert list(current.iterdir()) == []

    def test_can_replace_the_original(
        self, tmp_path: Path, subtests: pytest.Subtests
    ) -> None:
        """That is what a build pipeline wants, which may also run twice."""
        wheel = build_wheel(tmp_path)
        report = slim_wheel(wheel, tmp_path, EVERYTHING)
        with subtests.test("the directory holds the new wheel only"):
            assert list(tmp_path.iterdir()) == [wheel]
            assert wheel.stat().st_size == report.new_size

        slimmed = wheel.read_bytes()
        again = slim_wheel(wheel, tmp_path, EVERYTHING)
        with subtests.test("slimming again does nothing"):
            assert again.savings == 0
            assert wheel.read_bytes() == slimmed, "the wheel changed"

    def test_dry_run_writes_nothing(
        self, tmp_path: Path, subtests: pytest.Subtests
    ) -> None:
        """It shows what would happen, with the same numbers."""
        wheel = build_wheel(tmp_path / "dist")
        before = wheel.read_bytes()
        dry = slim_wheel(wheel, None, EVERYTHING)
        with subtests.test("no file is written or changed"):
            assert dry.output is None
            assert wheel.read_bytes() == before, "the original changed"
            assert [path.name for path in tmp_path.rglob("*")] == ["dist", WHEEL_NAME]
        real = slim_wheel(wheel, tmp_path / "out", EVERYTHING)
        with subtests.test("the report is that of a real run"):
            assert dry == replace(real, output=None)

    @pytest.mark.parametrize(
        ("extra", "message"),
        [
            pytest.param({f"{RECORD}.jws": "{}"}, "signed", id="signed"),
            pytest.param(
                {"other-1.0.dist-info/RECORD": ""}, "one RECORD", id="two RECORD files"
            ),
        ],
    )
    def test_refuses_wheels_that_can_not_be_rewritten(
        self, tmp_path: Path, extra: dict[str, str], message: str
    ) -> None:
        """The original is still there, and nothing else is left behind."""
        wheel = build_wheel(tmp_path, extra)
        before = wheel.read_bytes()
        with pytest.raises(InvalidWheelError, match=message):
            slim_wheel(wheel, tmp_path, EVERYTHING)
        assert wheel.read_bytes() == before, "the original changed"
        assert list(tmp_path.iterdir()) == [wheel], "something was left behind"


class TestCompression:
    """Every file is stored in the smallest way."""

    def test_files_are_stored_as_small_as_possible(
        self, tmp_path: Path, subtests: pytest.Subtests
    ) -> None:
        """Empty files can't get smaller, so only those are not compressed."""
        wheel = build_wheel(tmp_path, {"greetings/long.txt": "abcd efgh " * 5000})
        report = slim_wheel(wheel, tmp_path / "out")
        with zipfile.ZipFile(written(report)) as archive:
            for info in archive.infolist():
                data = archive.read(info)
                method = zipfile.ZIP_DEFLATED if data else zipfile.ZIP_STORED
                size = min(compressed_size(data, level) for level in (6, 9))
                with subtests.test(info.filename):
                    assert info.compress_type == method
                    assert info.compress_size == (size if data else 0)

    def test_highest_level_is_not_always_the_best(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """With zlib-ng, a small file can be larger at the highest level."""
        real = zlib.compressobj

        def worse(level: int, *, wbits: int) -> object:
            return real(0 if level == 9 else level, wbits=wbits)

        data = b"abcd efgh " * 1000
        monkeypatch.setattr(zlib, "compressobj", worse)
        (file,) = compress([data])
        assert len(file.data) == compressed_size(data, 6), "level 9 is worse now"

    def test_order_stays_the_same_when_little_can_wait(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Large files take longer, but the ones after them don't overtake them."""
        monkeypatch.setattr(_compression, "MOST_WAITING", 1000)
        files = [bytes([n]) * size for n, size in enumerate([900_000, 1, 0, 990, 20])]
        results = [
            zlib.decompress(f.data, -15) if f.size else b"" for f in compress(files)
        ]
        assert results == files

    def test_only_a_little_waits_in_memory(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A wheel of several gigabytes is never read as a whole."""
        monkeypatch.setattr(_compression, "MOST_WAITING", 1000)
        read = []

        def files() -> Iterator[bytes]:
            for number in range(100):
                read.append(number)
                yield b"x" * 400

        with closing(compress(files())) as compressed:
            next(compressed)
            assert len(read) == 3, "it should stop reading at 1000 bytes"

    def test_writes_what_python_would_write(self, tmp_path: Path) -> None:
        """Python has no function for data that is compressed already.

        So slimify uses parts of `zipfile` that are not documented. If a new version of
        Python changes those, this fails.
        """
        extra = {"greetings/é.txt": "Text.", "greetings/long.txt": "abcd " * 5000}
        wheel = build_wheel(tmp_path, extra)
        output = written(slim_wheel(wheel, tmp_path / "out"))
        expected = tmp_path / "expected.whl"
        with zipfile.ZipFile(output) as new, zipfile.ZipFile(expected, "w") as same:
            assert new.testzip() is None, "a checksum is wrong"
            for info in new.infolist():
                entry = zipfile.ZipInfo(info.filename, info.date_time)
                entry.external_attr = info.external_attr
                entry.create_system = info.create_system
                entry.compress_type = info.compress_type
                data = new.read(info)
                level = min((9, 6), key=lambda n, data=data: compressed_size(data, n))
                same.writestr(entry, data, compresslevel=level)
        assert output.read_bytes() == expected.read_bytes()

    def test_files_without_permissions_get_some(self, tmp_path: Path) -> None:
        """Otherwise nobody could read them after unpacking the wheel."""
        wheel = build_wheel(tmp_path)
        bare = tmp_path / "bare" / wheel.name
        bare.parent.mkdir()
        with zipfile.ZipFile(wheel) as old, zipfile.ZipFile(bare, "w") as new:
            for name in old.namelist():
                entry = zipfile.ZipInfo(name)
                new.writestr(entry, old.read(name))
                # `writestr` gives it some too, but they are only saved at the end.
                entry.external_attr = 0
        with zipfile.ZipFile(written(slim_wheel(bare, tmp_path / "out"))) as archive:
            modes = {info.external_attr >> 16 for info in archive.infolist()}
        assert modes == {0o600}
