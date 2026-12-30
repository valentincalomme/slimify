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
from slimify.slimming import SlimReport, slim_wheel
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


def compressed_size(data: bytes, level: int) -> int:
    """Return how much space this takes in a zip file, without the headers."""
    compressor = zlib.compressobj(level, wbits=-15)
    return len(compressor.compress(data) + compressor.flush())


def written(report: SlimReport) -> Path:
    """Return the new wheel."""
    assert report.output is not None, "no wheel was written"
    return report.output


class TestDefaults:
    """Without settings, files go and code stays."""

    def test_only_unnecessary_files_go(
        self, tmp_path: Path, subtests: pytest.Subtests
    ) -> None:
        """Someone who tries slimify gets a wheel that works like the original."""
        wheel = build_wheel(tmp_path)
        report = slim_wheel(wheel, tmp_path / "out")
        before, after = read_wheel(wheel), read_wheel(written(report))
        with subtests.test("the wheel keeps its name"):
            assert report.output == tmp_path / "out" / WHEEL_NAME
        with subtests.test("the tests are gone"):
            assert before.keys() - after.keys() == TESTS
        with subtests.test("the report names them"):
            assert {file.path for file in report.removed} == TESTS
        with subtests.test("only RECORD changed, which lists the files"):
            assert {path for path in after if after[path] != before[path]} == {RECORD}
            assert report.changed == ()

    def test_tidy_wheel_is_copied(
        self, tmp_path: Path, subtests: pytest.Subtests
    ) -> None:
        """When there is nothing to remove, the wheel stays the same to the byte."""
        clean = written(slim_wheel(build_wheel(tmp_path), tmp_path / "clean"))
        report = slim_wheel(clean, tmp_path / "out")
        with subtests.test("wheel"):
            assert written(report).read_bytes() == clean.read_bytes(), "it changed"
        with subtests.test("report"):
            assert (report.savings, report.removed) == (0, ())


class TestCodeSettings:
    """Users can go further, and remove comments and docstrings too."""

    def test_removes_comments_and_docstrings(
        self, tmp_path: Path, subtests: pytest.Subtests
    ) -> None:
        """The settings reach the code."""
        report = slim_wheel(build_wheel(tmp_path), tmp_path / "out", EVERYTHING)
        files = read_wheel(written(report))
        core = files["greetings/core.py"].decode()
        with subtests.test("comments are gone"):
            assert "translators" not in core
        with subtests.test("docstrings are gone"):
            assert "Greet someone" not in core
        with subtests.test("licences stay"):
            assert "Copyright" in core
        with subtests.test("help of a command stays"):
            assert '"""Print a greeting."""' in files["greetings/cli.py"].decode()
        with subtests.test("the report names the modules"):
            assert {file.path for file in report.changed} == {
                "greetings/__init__.py",
                "greetings/cli.py",
                "greetings/core.py",
            }

    def test_each_setting_saves_more(self, tmp_path: Path) -> None:
        """Otherwise, there is no reason to go further."""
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

    def test_path_of_a_module_decides_its_scopes(self, tmp_path: Path) -> None:
        """Slimming knows where a module is in the wheel, and not only what is in it."""
        source = '"""Doc."""\nx = 1\n'
        names = ["greetings/_a.py", "greetings/b.py", "greetings/_c/__init__.py"]
        wheel = build_wheel(tmp_path, dict.fromkeys(names, source))
        report = slim_wheel(wheel, None, Settings(docstrings=("private-modules:all",)))
        changed = {file.path for file in report.changed}
        assert changed == {"greetings/_a.py", "greetings/_c/__init__.py"}

    def test_code_that_can_not_be_parsed_is_left_alone(
        self, tmp_path: Path, subtests: pytest.Subtests
    ) -> None:
        """It is no reason to give up on the rest."""
        old = b"print 'hello'  # note\n"
        wheel = build_wheel(tmp_path, {"greetings/old.py": old})
        report = slim_wheel(wheel, tmp_path / "out", EVERYTHING)
        with subtests.test("the report names it"):
            assert [file.path for file in report.skipped] == ["greetings/old.py"]
        with subtests.test("it stays the same"):
            assert read_wheel(written(report))["greetings/old.py"] == old
        with subtests.test("other modules are slimmed"):
            assert "greetings/core.py" in {file.path for file in report.changed}


class TestKeepAndRemove:
    """Users know best which files their package needs."""

    def test_keep_protects_a_file_and_what_it_needs(
        self, tmp_path: Path, subtests: pytest.Subtests
    ) -> None:
        """It is neither removed nor edited."""
        settings = Settings(
            comments=("all",), keep=("greetings/tests/test_core.py", "greetings/cli.py")
        )
        wheel = build_wheel(tmp_path)
        report = slim_wheel(wheel, tmp_path / "out", settings)
        before, after = read_wheel(wheel), read_wheel(written(report))
        with subtests.test("a kept test keeps the data that it may read"):
            assert before.keys() == after.keys()
        with subtests.test("a kept module is not edited"):
            assert after["greetings/cli.py"] == before["greetings/cli.py"]
        with subtests.test("other modules are"):
            assert after["greetings/core.py"] != before["greetings/core.py"]

    def test_keep_takes_a_directory(self, tmp_path: Path) -> None:
        """The name of a directory covers what is in it."""
        report = slim_wheel(
            build_wheel(tmp_path), None, Settings(keep=("greetings/tests",))
        )
        assert report.removed == ()

    @pytest.mark.parametrize(
        "pattern", ["greetings/w*", "greetings/words.json", "*.json"]
    )
    def test_remove_takes_extra_files(self, tmp_path: Path, pattern: str) -> None:
        """The user knows best, also when the code mentions the file."""
        settings = Settings(remove=(pattern,))
        report = slim_wheel(build_wheel(tmp_path), None, settings)
        assert {file.path for file in report.removed} == TESTS | {
            "greetings/words.json"
        }

    def test_remove_can_not_take_metadata(self, tmp_path: Path) -> None:
        """Without its metadata, a wheel can't be installed."""
        report = slim_wheel(
            build_wheel(tmp_path), tmp_path / "out", Settings(remove=("*",))
        )
        left = {path.split("/")[0] for path in read_wheel(written(report))}
        assert left == {"greetings-1.0.dist-info"}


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


class TestReadingDocstrings:
    """Code that reads docstrings may break without them, so it is reported."""

    @pytest.mark.parametrize(
        "code", ["print(len.__doc__)", "x.__doc__", "inspect.getdoc(x)"]
    )
    def test_is_reported_if_docstrings_go(self, tmp_path: Path, code: str) -> None:
        """All of these need the docstrings of other objects."""
        wheel = build_wheel(tmp_path, {"greetings/odd.py": code})
        report = slim_wheel(wheel, None, EVERYTHING)
        assert report.reads_docstrings == ("greetings/odd.py",)

    def test_is_not_reported_if_docstrings_stay(self, tmp_path: Path) -> None:
        """A warning about nothing teaches people to ignore warnings."""
        wheel = build_wheel(tmp_path, {"greetings/odd.py": "print(len.__doc__)"})
        report = slim_wheel(wheel, None, Settings(comments=("all",)))
        assert report.reads_docstrings == ()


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
                    if info.filename not in TESTS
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

        data = b"x" * 1000
        assert slimming._best_level(data) == 9, "level 9 is best with this zlib"
        monkeypatch.setattr(slimming.zlib, "compressobj", worse)
        assert slimming._best_level(data) == 6, "level 9 is worse now"
