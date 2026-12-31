"""Tests for the inspection of wheels."""

import ast
import errno
import zipfile
from collections.abc import Callable
from pathlib import Path

import pytest

from slimify._references import find_references
from slimify.inspection import Category, InvalidWheelError, inspect_wheel
from tests.conftest import MakeWheel

CORE = {"demo/__init__.py": "", "demo/core.py": "def run(): ..."}
TEST = "def test_run(): ..."


def flagged(wheel: Path) -> dict[str, Category]:
    """Return the category of each flagged file."""
    return {file.path: file.category for file in inspect_wheel(wheel).flagged}


class TestUnnecessaryFiles:
    """Files that nobody needs after installing are flagged by their path."""

    @pytest.mark.parametrize(
        ("path", "category"),
        [
            ("tests/test_core.py", Category.TESTS),
            ("demo/tests/__init__.py", Category.TESTS),
            ("demo/tests/data/input.json", Category.TESTS),
            ("demo/tests/setup.py", Category.TESTS),
            ("demo/test_core.py", Category.TESTS),
            ("demo/core_test.py", Category.TESTS),
            ("demo/conftest.py", Category.TESTS),
            ("demo-1.0.data/purelib/demo/tests/test_core.py", Category.TESTS),
            ("docs/index.md", Category.DOCS),
            ("demo/examples/first.py", Category.DOCS),
            ("demo/README.md", Category.DOCS),
            ("demo/_fast.pyx", Category.SOURCES),
            ("demo/__pycache__/core.cpython-312.pyc", Category.BYTECODE),
            ("demo/core.pyc", Category.BYTECODE),
            ("demo/.DS_Store", Category.LEFTOVERS),
            (".github/workflows/ci.yml", Category.LEFTOVERS),
            ("setup.py", Category.LEFTOVERS),
            ("demo/Cargo.toml", Category.LEFTOVERS),
            ("demo/hatch_build.py", Category.LEFTOVERS),
            ("demo/uv.lock", Category.LEFTOVERS),
        ],
    )
    def test_are_flagged_with_their_category(
        self, make_wheel: MakeWheel, path: str, category: Category
    ) -> None:
        """The category tells the user why, and nothing else is flagged."""
        assert flagged(make_wheel({**CORE, path: TEST})) == {path: category}

    @pytest.mark.parametrize(
        "path",
        [
            "demo/py.typed",
            "demo/core.pyi",
            "demo/cmake/CMakeLists.txt",
            "demo/data.json",
            "demo/testing.py",
            "demo/test_data.py",
            "demo/_fast.pxd",
            "demo/include/demo.h",
            "demo/include/demo_api.c",
            "demo/sourceless.pyc",
            "demo/LICENSE",
            "demo-1.0.dist-info/licenses/docs/README.md",
            "demo-1.0.data/scripts/setup.py",
            "demo-1.0.data/data/share/doc/README.md",
        ],
    )
    def test_do_not_include_files_that_may_be_needed(
        self, make_wheel: MakeWheel, path: str
    ) -> None:
        """When in doubt, a file stays."""
        assert flagged(make_wheel({**CORE, path: "x = 1"})) == {}

    @pytest.mark.parametrize(
        "name",
        [
            "README.md",
            "examples/first.md",
            "docs/index.md",
            "tests/test_script.py",
            "scripts/test_script.py",
            "assets/pyproject.toml",
        ],
    )
    @pytest.mark.parametrize("folder", ["demo/.agents/skills/demo", "demo/skills/docs"])
    def test_do_not_include_parts_of_a_skill(
        self, make_wheel: MakeWheel, folder: str, name: str
    ) -> None:
        """A coding agent reads all of it, and only SKILL.md says what is in there."""
        files = {f"{folder}/SKILL.md": "", f"{folder}/{name}": TEST}
        assert flagged(make_wheel({**CORE, **files})) == {}

    def test_include_a_skill_among_the_tests(self, make_wheel: MakeWheel) -> None:
        """A package that works with skills has some to test with."""
        folder = "demo/tests/skills/demo"
        files = {f"{folder}/SKILL.md": "", f"{folder}/examples/first.md": ""}
        found = flagged(make_wheel({**CORE, **files}))
        assert found == dict.fromkeys(files, Category.TESTS)

    def test_include_bytecode_in_a_skill(self, make_wheel: MakeWheel) -> None:
        """Python makes it again when it runs the script."""
        folder = "demo/skills/demo"
        bytecode = f"{folder}/scripts/__pycache__/run.cpython-312.pyc"
        files = {f"{folder}/SKILL.md": "", bytecode: ""}
        assert flagged(make_wheel({**CORE, **files})) == {bytecode: Category.BYTECODE}

    def test_are_found_in_a_package_with_a_skill_at_its_top(
        self, make_wheel: MakeWheel
    ) -> None:
        """Otherwise the whole package would count as the skill."""
        test = "demo/tests/test_core.py"
        files = {"demo/SKILL.md": "", test: TEST}
        assert flagged(make_wheel({**CORE, **files})) == {test: Category.TESTS}

    @pytest.mark.parametrize(
        ("code", "is_test"),
        [
            pytest.param("async def test_run(): ...", True, id="function"),
            pytest.param("class TestRun: ...", True, id="Test in front"),
            pytest.param("class RunTest: ...", True, id="Test at the end"),
            pytest.param("class RunTests: ...", True, id="Tests at the end"),
            pytest.param("def run_test(): ...", False, id="test at the end"),
            pytest.param(
                "class Run:\n    def test_run(self): ...", False, id="method elsewhere"
            ),
            pytest.param("test_run = 1", False, id="variable"),
        ],
    )
    def test_need_tests_inside_if_only_the_name_says_so(
        self, make_wheel: MakeWheel, code: str, *, is_test: bool
    ) -> None:
        """Only what pytest or unittest would run counts, since names can mislead."""
        was_flagged = bool(flagged(make_wheel({**CORE, "demo/test_run.py": code})))
        assert was_flagged == is_test, (
            f"it was {'flagged' if was_flagged else 'not flagged'} with {code!r} in it"
        )


class TestFilesInUse:
    """A file stays if the package refers to it, whatever its name is."""

    @pytest.mark.parametrize(
        "statement",
        [
            "import demo.tests.helper",
            "from demo.tests import helper",
            "from demo.tests.helper import x",
            "from .tests.helper import x",
            "from .tests import helper",
            pytest.param(
                "def run():\n    from . import tests\n    from .tests import helper",
                id="inside a function",
            ),
            "RUNNER = 'demo.tests.helper.Runner'",
        ],
    )
    def test_imported_tests_stay_with_what_they_need(
        self, make_wheel: MakeWheel, statement: str, subtests: pytest.Subtests
    ) -> None:
        """Imports are followed, with what is imported from there and its data."""
        wheel = make_wheel(
            {
                **CORE,
                "demo/core.py": statement,
                "demo/tests/__init__.py": "",
                "demo/tests/helper.py": "from . import deeper",
                "demo/tests/deeper.py": "",
                "demo/tests/data.json": "",
                "demo/tests/test_core.py": TEST,
            }
        )
        report = inspect_wheel(wheel)
        with subtests.test("the other tests are flagged"):
            assert [file.path for file in report.flagged] == ["demo/tests/test_core.py"]
        with subtests.test("the report names what is in use"):
            assert report.in_use == (
                "demo/tests/__init__.py",
                "demo/tests/data.json",
                "demo/tests/deeper.py",
                "demo/tests/helper.py",
            )

    def test_data_of_unused_tests_is_flagged(self, make_wheel: MakeWheel) -> None:
        """That the package around the tests is in use does not matter."""
        wheel = make_wheel(
            {
                **CORE,
                "demo/core.py": "import demo\nWORD = 'tests'",
                "demo/tests/__init__.py": "",
                "demo/tests/data.json": "",
            }
        )
        assert flagged(wheel).keys() == {
            "demo/tests/__init__.py",
            "demo/tests/data.json",
        }

    def test_imported_docs_package_stays_whole(self, make_wheel: MakeWheel) -> None:
        """A package that happens to be called docs can be part of the public API."""
        wheel = make_wheel(
            {
                **CORE,
                "demo/core.py": "import demo.docs",
                "demo/docs/__init__.py": "",
                "demo/docs/public.py": "",
            }
        )
        assert flagged(wheel) == {}

    @pytest.mark.parametrize(
        ("code", "path"),
        [
            ("OPEN = root / 'examples' / name", "demo/examples/first.rst"),
            ("OPEN = 'examples/first.rst'", "demo/examples/first.rst"),
            ("OPEN = 'template.c'", "demo/template.c"),
            ("OPEN = 'setup.cfg'", "demo/setup.cfg"),
        ],
    )
    def test_files_that_are_opened_by_name_stay(
        self, make_wheel: MakeWheel, code: str, path: str, subtests: pytest.Subtests
    ) -> None:
        """A file whose name is in a string may be opened at runtime."""
        report = inspect_wheel(make_wheel({**CORE, "demo/core.py": code, path: ""}))
        with subtests.test("it is not flagged"):
            assert report.flagged == ()
        with subtests.test("the report names it"):
            assert report.in_use == (path,)

    def test_one_opened_source_keeps_the_others(self, make_wheel: MakeWheel) -> None:
        """A package that opens one of its sources likely opens the others too."""
        wheel = make_wheel(
            {
                **CORE,
                "demo/core.py": "OPEN = 'one.c'",
                "demo/one.c": "",
                "demo/two.c": "",
            }
        )
        assert flagged(wheel) == {}

    def test_survives_code_that_does_not_parse(self, make_wheel: MakeWheel) -> None:
        """Python 2 code and templates are common in wheels."""
        wheel = make_wheel(
            {
                **CORE,
                "demo/old.py": "print 'hello'",
                "demo/test_old.py": "print 'hello'",
                "demo/tests/test_core.py": TEST,
            }
        )
        assert flagged(wheel) == {"demo/tests/test_core.py": Category.TESTS}


class TestEntryPoints:
    """Commands and plugins are loaded by name, from outside the package."""

    def test_their_modules_stay(self, make_wheel: MakeWheel) -> None:
        """Commands and plugins are loaded by name, from outside the package."""
        wheel = make_wheel(
            {
                **CORE,
                "demo/examples/first.py": "",
                "demo-1.0.dist-info/entry_points.txt": (
                    "[console_scripts]\ndemo = demo.examples.first:main [extra]\n"
                ),
            }
        )
        assert flagged(wheel) == {}

    def test_odd_ones_count_too(self, make_wheel: MakeWheel) -> None:
        """Odd ones count too: signs, names that come back, and a second file."""
        first = (
            "[one]\nx = tests.a:main\nx = tests.a:other\npercent = %(b)s\n"
            "y:z = tests.b\n[two]\n\xff = tests.c:x\n"
        )
        wheel = make_wheel(
            {
                **{f"tests/{letter}.py": "" for letter in "abcde"},
                "a-1.0.dist-info/entry_points.txt": "broken",
                "b-1.0.dist-info/entry_points.txt": first,
                "c-1.0.dist-info/entry_points.txt": "[three]\nx = tests.d",
            }
        )
        assert flagged(wheel) == {"tests/e.py": Category.TESTS}

    def test_a_broken_file_names_no_modules(self, make_wheel: MakeWheel) -> None:
        """A file that can't be read names no modules."""
        wheel = make_wheel(
            {
                **CORE,
                "demo/examples/first.py": "",
                "demo-1.0.dist-info/entry_points.txt": "a = demo.examples.first:run",
            }
        )
        assert flagged(wheel) == {"demo/examples/first.py": Category.DOCS}


class TestReferences:
    """Modules are found in imports, and in strings that look like one."""

    @pytest.mark.parametrize(
        ("statement", "package", "expected"),
        [
            pytest.param(
                "from . import x",
                "a.b.c",
                {"a.b.c", "a.b.c.x"},
                id="from the same package",
            ),
            pytest.param(
                "from .. import x",
                "a.b.c",
                {"a.b", "a.b.x"},
                id="from the package above",
            ),
            pytest.param(
                "from ...d import x",
                "a.b.c",
                {"a.d", "a.d.x"},
                id="from another package",
            ),
            pytest.param("import x.y", "a", {"x.y"}, id="absolute"),
            pytest.param(f"x = 'a.{'b' * 198}'", "a", {f"a.{'b' * 198}"}, id="string"),
            pytest.param(f"x = 'a.{'b' * 199}'", "a", set(), id="string is too long"),
        ],
    )
    def test_name_the_modules_that_code_refers_to(
        self, statement: str, package: str, expected: set[str]
    ) -> None:
        """Relative imports start from the package, and long strings are no names."""
        assert find_references(ast.parse(statement), package).modules == expected


class TestSavings:
    """The report says what removing the files is worth."""

    def test_match_a_wheel_without_the_files(
        self, make_wheel: MakeWheel, subtests: pytest.Subtests
    ) -> None:
        """The estimate equals the difference with a wheel that never had the files."""
        extra = {"demo/tests/__init__.py": "", "demo/tests/test_core.py": TEST * 100}
        small = make_wheel(CORE).stat().st_size
        report = inspect_wheel(make_wheel({**CORE, **extra}))
        with subtests.test("bytes"):
            assert report.savings == report.size - small
        with subtests.test("percentage"):
            percent = 100 * report.savings / report.size
            assert report.savings_percent == pytest.approx(percent)


class TestUnreadableWheels:
    """A file that can't be read as a wheel gives a clear error."""

    def test_rejects_a_file_that_is_not_a_zip(self, tmp_path: Path) -> None:
        """A wheel is a zip file with another name."""
        path = tmp_path / "demo.whl"
        path.write_text("not a zip")
        with pytest.raises(InvalidWheelError, match="not a zip file"):
            inspect_wheel(path)

    def test_rejects_a_zip_without_metadata(self, tmp_path: Path) -> None:
        """Another zip file could be anything, so its files are not judged."""
        path = tmp_path / "demo.whl"
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("demo/__init__.py", "")
        with pytest.raises(InvalidWheelError, match=r"no \.dist-info directory"):
            inspect_wheel(path)

    def test_rejects_files_without_a_name(self, make_wheel: MakeWheel) -> None:
        """There is no place where such a file could be installed."""
        with pytest.raises(InvalidWheelError, match="a file without a name"):
            inspect_wheel(make_wheel({".": ""}))

    @pytest.mark.parametrize(
        "find",
        [
            pytest.param(bytes.rindex, id="in the list of files"),
            pytest.param(bytes.index, id="in front of the file itself"),
        ],
    )
    def test_rejects_a_damaged_name(
        self, make_wheel: MakeWheel, find: Callable[[bytes, bytes], int]
    ) -> None:
        """A zip file has each name twice, and Python can fail to decode both."""
        # Slimify only reads code if there is something that the code could need.
        wheel = make_wheel({"demo/é.py": "", "tests/test_demo.py": ""})
        content = bytearray(wheel.read_bytes())
        content[find(bytes(content), "é.py".encode())] = 0xFF
        wheel.write_bytes(content)
        with pytest.raises(InvalidWheelError, match=r"not a readable wheel: .*decode"):
            inspect_wheel(wheel)

    @pytest.mark.parametrize(
        ("code", "error", "message"),
        [
            pytest.param(
                errno.EINVAL,
                InvalidWheelError,
                r"not a readable wheel: .*reason",
                id="the wheel points before its start",
            ),
            pytest.param(errno.EIO, OSError, "reason", id="the disk fails"),
        ],
    )
    def test_blames_the_wheel_only_if_it_is_to_blame(
        self,
        make_wheel: MakeWheel,
        monkeypatch: pytest.MonkeyPatch,
        code: int,
        error: type[Exception],
        message: str,
    ) -> None:
        """The system gives the same type of error for both, with another number."""
        wheel = make_wheel({**CORE, "demo/tests/test_core.py": TEST})

        def read(*_: object) -> bytes:
            raise OSError(code, "reason")

        monkeypatch.setattr(zipfile.ZipFile, "read", read)
        with pytest.raises(error, match=message):
            inspect_wheel(wheel)

    @pytest.mark.parametrize("path", ["demo-1.0.data", "demo-1.0.data/purelib"])
    def test_data_directory_can_be_a_file(
        self, make_wheel: MakeWheel, path: str
    ) -> None:
        """It is odd, but it is not a reason to stop."""
        assert flagged(make_wheel({path: ""})) == {}
