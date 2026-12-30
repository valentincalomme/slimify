"""Tests for what slimming takes out of a wheel."""

from dataclasses import replace
from pathlib import Path

import pytest

from slimify.settings import Override, Settings
from slimify.slimming import slim_wheel
from tests.demo import RECORD, WHEEL_NAME, build_wheel, read_wheel, written

TESTS = {
    "greetings/tests/__init__.py",
    "greetings/tests/names.csv",
    "greetings/tests/test_core.py",
}
EVERYTHING = Settings(comments=("all",), docstrings=("all",))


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
        before, after = read_wheel(wheel), read_wheel(written(report))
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
