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
def test_flags_unnecessary_files(
    make_wheel: MakeWheel, path: str, category: Category
) -> None:
    """Each kind of unnecessary file is recognised, and nothing else is flagged."""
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
def test_leaves_other_files_alone(make_wheel: MakeWheel, path: str) -> None:
    """Files that may be needed are not flagged."""
    assert flagged(make_wheel({**CORE, path: "x = 1"})) == {}


@pytest.mark.parametrize(
    "statement",
    [
        "import demo.tests.helper",
        "from demo.tests import helper",
        "from demo.tests.helper import x",
        "from .tests.helper import x",
        "from .tests import helper",
        "def run():\n    from . import tests\n    from .tests import helper",
        "RUNNER = 'demo.tests.helper.Runner'",
    ],
)
def test_keeps_tests_that_the_package_uses(
    make_wheel: MakeWheel, statement: str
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
    assert [file.path for file in report.flagged] == ["demo/tests/test_core.py"]
    assert report.in_use == (
        "demo/tests/__init__.py",
        "demo/tests/data.json",
        "demo/tests/deeper.py",
        "demo/tests/helper.py",
    )


def test_data_of_unused_tests_is_flagged(make_wheel: MakeWheel) -> None:
    """That the package around the tests is in use does not matter."""
    wheel = make_wheel(
        {
            **CORE,
            "demo/core.py": "import demo\nWORD = 'tests'",
            "demo/tests/__init__.py": "",
            "demo/tests/data.json": "",
        }
    )
    assert len(flagged(wheel)) == 2


def test_keeps_modules_of_entry_points(make_wheel: MakeWheel) -> None:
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


def test_reads_all_entry_points(make_wheel: MakeWheel) -> None:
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


@pytest.mark.parametrize(
    ("statement", "package", "expected"),
    [
        ("from . import x", "a.b.c", {"a.b.c", "a.b.c.x"}),
        ("from .. import x", "a.b.c", {"a.b", "a.b.x"}),
        ("from ...d import x", "a.b.c", {"a.d", "a.d.x"}),
        ("import x.y", "a", {"x.y"}),
        (f"x = 'a.{'b' * 198}'", "a", {f"a.{'b' * 198}"}),
        (f"x = 'a.{'b' * 199}'", "a", set()),
    ],
)
def test_references(statement: str, package: str, expected: set[str]) -> None:
    """Relative imports start from the package, and long strings are no names."""
    assert find_references(ast.parse(statement), package).modules == expected


def test_ignores_broken_entry_points(make_wheel: MakeWheel) -> None:
    """A file that can't be read names no modules."""
    wheel = make_wheel(
        {
            **CORE,
            "demo/examples/first.py": "",
            "demo-1.0.dist-info/entry_points.txt": "demo = demo.examples.first:main",
        }
    )
    assert flagged(wheel) == {"demo/examples/first.py": Category.DOCS}


@pytest.mark.parametrize(
    ("code", "path"),
    [
        ("OPEN = root / 'examples' / name", "demo/examples/first.rst"),
        ("OPEN = 'examples/first.rst'", "demo/examples/first.rst"),
        ("OPEN = 'template.c'", "demo/template.c"),
        ("OPEN = 'setup.cfg'", "demo/setup.cfg"),
    ],
)
def test_keeps_files_that_are_opened_by_name(
    make_wheel: MakeWheel, code: str, path: str
) -> None:
    """A file whose name is in a string may be opened at runtime."""
    report = inspect_wheel(make_wheel({**CORE, "demo/core.py": code, path: ""}))
    assert report.flagged == ()
    assert report.in_use == (path,)


def test_keeps_docs_package_whole_when_in_use(make_wheel: MakeWheel) -> None:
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


def test_keeps_all_sources_of_a_compiler(make_wheel: MakeWheel) -> None:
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


@pytest.mark.parametrize(
    ("code", "is_test"),
    [
        ("async def test_run(): ...", True),
        ("class TestRun: ...", True),
        ("class RunTest: ...", True),
        ("class RunTests: ...", True),
        ("def run_test(): ...", False),
        ("class Run:\n    def test_run(self): ...", False),
        ("test_run = 1", False),
    ],
)
def test_needs_tests_in_a_file_with_such_a_name(
    make_wheel: MakeWheel, code: str, *, is_test: bool
) -> None:
    """Only what pytest or unittest would run counts, since the name can be a chance."""
    assert bool(flagged(make_wheel({**CORE, "demo/test_run.py": code}))) == is_test


def test_survives_code_that_does_not_parse(make_wheel: MakeWheel) -> None:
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


def test_savings_match_a_wheel_without_the_files(make_wheel: MakeWheel) -> None:
    """The estimate equals the difference with a wheel that never had the files."""
    extra = {"demo/tests/__init__.py": "", "demo/tests/test_core.py": TEST * 100}
    small = make_wheel(CORE).stat().st_size
    report = inspect_wheel(make_wheel({**CORE, **extra}))
    assert report.savings == report.size - small
    assert report.savings_percent == pytest.approx(100 * report.savings / report.size)


def test_rejects_other_files(tmp_path: Path) -> None:
    """Files that are not wheels give a clear error."""
    path = tmp_path / "demo.whl"
    path.write_text("not a zip")
    with pytest.raises(InvalidWheelError, match="not a zip file"):
        inspect_wheel(path)

    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("demo/__init__.py", "")
    with pytest.raises(InvalidWheelError, match=r"no \.dist-info directory"):
        inspect_wheel(path)


def test_rejects_files_without_a_name(make_wheel: MakeWheel) -> None:
    """There is no place where such a file could be installed."""
    with pytest.raises(InvalidWheelError, match="a file without a name"):
        inspect_wheel(make_wheel({".": ""}))


@pytest.mark.parametrize("path", ["demo-1.0.data", "demo-1.0.data/purelib"])
def test_data_directory_can_be_a_file(make_wheel: MakeWheel, path: str) -> None:
    """It is odd, but it is not a reason to stop."""
    assert flagged(make_wheel({path: ""})) == {}


def test_rejects_wheels_that_point_nowhere(
    make_wheel: MakeWheel, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The system refuses to read before the start of a file, but the wheel is to blame."""
    wheel = make_wheel({**CORE, "demo/tests/test_core.py": TEST})

    def fail(code: int) -> Callable[..., bytes]:
        def read(*_: object) -> bytes:
            raise OSError(code, "reason")

        return read

    monkeypatch.setattr(zipfile.ZipFile, "read", fail(errno.EINVAL))
    with pytest.raises(InvalidWheelError, match=r"not a readable wheel: .*reason"):
        inspect_wheel(wheel)
    monkeypatch.setattr(zipfile.ZipFile, "read", fail(errno.EIO))
    with pytest.raises(OSError, match="reason"):
        inspect_wheel(wheel)
