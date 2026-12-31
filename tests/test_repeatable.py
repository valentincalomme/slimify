"""Slimming is deterministic and idempotent, which users can rely on.

The same wheel and settings always give the same files, and slimming the result again
changes nothing.
"""

import contextlib
import os
import random
import subprocess
import sys
import sysconfig
import zipfile
import zlib
from collections.abc import Mapping
from pathlib import Path, PurePosixPath

import pytest
from hypothesis import HealthCheck, example, given, reject, settings
from hypothesis import strategies as st

from slimify._source import CannotSlimError, slim_source
from slimify._target import find_target
from slimify._trim import trim_text
from slimify.cli import main
from slimify.settings import Code, Comments, Docstrings, Override, Settings
from slimify.slimming import SlimReport, slim_wheel
from tests.demo import RECORD, build_wheel, read_wheel

EVERYTHING = Settings(comments=("all",), docstrings=("all",), code=tuple(Code))
# Rules out some versions and systems, so that there is code for others.
TARGET = find_target("greetings-1.0-cp313-cp313-win_amd64.whl", "")

# Runs in a new process, because Python orders sets differently in each one.
SLIM = """
import sys
from slimify.settings import Code, Settings
from slimify.slimming import slim_wheel
everything = Settings(("all",), ("sections", "private:all"), tuple(Code))
slim_wheel(sys.argv[1], sys.argv[2], everything)
"""

LINES = [
    "",
    "Text.",
    "Args:",
    "Returns:",
    "Returns",
    "-------",
    "Notes",
    "Example:",
    ">>> f(1)",
    "```python",
    "```",
    ":return:",
    ":param a: One.",
]
TEXTS = st.lists(
    st.tuples(st.sampled_from(["", "    ", "        "]), st.sampled_from(LINES))
).map(lambda lines: "\n".join(indent + line for indent, line in lines))
PARTS = st.sets(st.sampled_from(Docstrings).filter(lambda part: part != Docstrings.ALL))

NOTES = st.sampled_from(
    [
        "# note",
        "# note  # noqa",
        "# noqa # type: ignore",
        "# TODO: more",
        "#   of the same",
        "# TODO # noqa",
        "# Copyright 2026 Ada",
        "# TODO: fix the licence",
        "# pylint: disable=missing-license",
        "# slimify: keep",
        "# noqa  # slimify: keep",
        "# slimify: keep-comments",
        "# slimify: keep-docstrings",
        "# slimify: skip-file",
        "# coding: ascii",
    ]
)
STATEMENTS = st.sampled_from(
    [
        "",
        "x = 1",
        '"""Doc.\n\n    Args:\n        a: One.\n    """',
        "'docs/a.md'",
        "''",
        "'Doc.'; x = 1",
        "'Doc.' 'More.'",
        "def f():\n    'Doc.'",
        "def _f():\n    'Doc.'\n    return 'docs/b.md'",
        "def f(): 'Doc.'; 'Another.'",
        "class A:\n    '''Doc.'''\n    # note\n    x = 1",
        "from . import tests",
        "import greetings.a",
        "assert x",
        "assert __doc__",
        "def f():\n    assert x\n    'Text.'",
        "def f(a: int) -> int:\n    x: int = [\n        1,\n    ]\n\n    x: int",
        "logger.debug('docs/b.md')",
        "import sys",
        "if sys.version_info < (3, 12):\n    from . import tests",
        "if sys.version_info < (3, 12):\n    'Text.'\nelse:\n    assert x",
        "if x:\n    y\nelif sys.platform != 'win32':\n    'docs/a.md'\nelse:\n    z",
    ]
)
SOURCES = st.lists(
    STATEMENTS | NOTES | st.builds("{}  {}".format, STATEMENTS, NOTES), max_size=5
).map("\n".join)
KINDS = st.lists(st.sampled_from([*Comments, "# note", "# TODO*"]), unique=True).map(
    tuple
)
DOC_PARTS = st.lists(
    st.sampled_from([*Docstrings, "private:all", "modules:all"]), unique=True
).map(tuple)
CODE = st.lists(st.sampled_from(Code), unique=True).map(tuple)
SETTINGS = st.builds(
    Settings,
    code=CODE,
    comments=KINDS,
    docstrings=DOC_PARTS,
    keep=st.sampled_from([(), ("greetings/tests",), ("*/a.py",)]),
    remove=st.sampled_from([(), ("*.md",), ("greetings/a",)]),
    overrides=st.lists(
        st.builds(
            Override,
            files=st.sampled_from([("greetings/a.py",), ("greetings/*",)]),
            comments=st.none() | KINDS,
            docstrings=st.none() | DOC_PARTS,
            code=st.none() | CODE,
        ),
        max_size=2,
    ).map(tuple),
)
FILES = st.dictionaries(
    st.sampled_from(
        [
            "greetings/a.py",
            "greetings/a/__init__.py",
            "greetings/a.pyc",
            "greetings/a.pyi",
            "greetings/tests.py",
            "greetings/tests/a.py",
            "greetings/test_a.py",
            "greetings/docs/a.md",
            "greetings/docs/b.md",
            "greetings-1.0.data/purelib/greetings/a.py",
        ]
    ),
    SOURCES,
    max_size=5,
)


def slim_twice(
    wheel: Path, directory: Path, chosen: Settings
) -> tuple[SlimReport, SlimReport]:
    """Slim a wheel, and check that slimming the result changes nothing."""
    first = slim_wheel(wheel, directory / "first", chosen)
    assert first.output is not None
    second = slim_wheel(first.output, directory / "second", chosen)
    assert second.output is not None
    assert second.removed == (), "the second time, more files went"
    assert second.changed == (), "the second time, more code went"
    assert second.output.read_bytes() == first.output.read_bytes()
    return first, second


def turn_compression_off(monkeypatch: pytest.MonkeyPatch) -> None:
    """Pretend to be a system with a zlib that is as bad as can be."""
    real = zlib.compressobj

    def store(_: int, method: int = zlib.DEFLATED, wbits: int = 15) -> object:
        return real(0, method, wbits)

    monkeypatch.setattr(zlib, "compressobj", store)


class TestIdempotent:
    """There is nothing left to do after the first time."""

    @pytest.mark.parametrize(
        ("source", "chosen"),
        [
            pytest.param(
                "x = 1  # note  # noqa",
                Settings(comments=("directives", "# note")),
                id="without its directive, a comment matches a pattern",
            ),
            pytest.param(
                '"""Doc.\n:return:\nReturns\n    :param a: One.\n-------\n"""',
                Settings(docstrings=("sections",)),
                id="without a field, two lines are a section",
            ),
        ],
    )
    def test_code_uncovered_by_the_first_change(
        self, source: str, chosen: Settings
    ) -> None:
        """What one removal brings to light goes right away."""
        result = slim_source(source.encode(), chosen)
        assert len(result) < len(source), "nothing was removed"
        assert slim_source(result, chosen) == result

    def test_file_that_only_a_docstring_names(self, tmp_path: Path) -> None:
        """It goes the first time, also when the docstring stays."""
        extra = {
            "greetings/a.py": '"""docs/a.md"""\n',
            "greetings/docs/a.md": "Text.",
            "greetings/b.py": 'x = "examples/b.md"\n',
            "greetings/examples/b.md": "Text.",
        }
        wheel = build_wheel(tmp_path, extra)
        for name, chosen in {"files": Settings(), "all": EVERYTHING}.items():
            report, _ = slim_twice(wheel, tmp_path / name, chosen)
            removed = {file.path for file in report.removed}
            assert "greetings/docs/a.md" in removed
            assert "greetings/examples/b.md" not in removed, "code can open this one"

    def test_file_that_only_code_for_another_version_names(
        self, tmp_path: Path
    ) -> None:
        """Once that code is gone, nothing needs the file anymore."""
        source = "import sys\nif sys.version_info < (3, 5):\n    x = 'docs/a.md'\n"
        metadata = "Metadata-Version: 2.1\nName: greetings\nRequires-Python: >=3.11\n"
        extra = {
            "greetings/a.py": source,
            "greetings/docs/a.md": "Text.",
            "greetings-1.0.dist-info/METADATA": metadata,
        }
        chosen = Settings(code=("other-versions",))
        report, _ = slim_twice(build_wheel(tmp_path, extra), tmp_path, chosen)
        assert "greetings/docs/a.md" in {file.path for file in report.removed}

    def test_two_files_for_one_module(self, tmp_path: Path) -> None:
        """Both are slimmed, although Python only imports one of them."""
        names = {"greetings/a.py", "greetings/a/__init__.py"}
        wheel = build_wheel(tmp_path, dict.fromkeys(sorted(names), "x = 1  # note\n"))
        report, _ = slim_twice(wheel, tmp_path, EVERYTHING)
        assert names <= {file.path for file in report.changed}

    @given(TEXTS, PARTS)
    @example("Text.\n:return:\nReturns\n    :param a: One.\n-------", {"sections"})
    def test_any_docstring(self, text: str, parts: set[str]) -> None:
        """Trimming ends where trimming again changes nothing."""
        once = trim_text(text, parts)
        assert trim_text(once, parts) == once

    @given(SOURCES, SETTINGS)
    @example("x = 1  # note  # noqa", Settings(comments=("directives", "# note")))
    def test_any_module(self, source: str, chosen: Settings) -> None:
        """The result can be read, and has nothing left to remove."""
        path = PurePosixPath("greetings/_a.py")
        try:
            once = slim_source(source.encode(), chosen, path, target=TARGET)
        except CannotSlimError:
            reject()
        assert slim_source(once, chosen, path, target=TARGET) == once

    @settings(suppress_health_check=[HealthCheck.function_scoped_fixture])
    @given(FILES, SETTINGS)
    def test_any_wheel(
        self, tmp_path: Path, files: Mapping[str, str], chosen: Settings
    ) -> None:
        """Files, code and bytes are all the same the second time."""
        slim_twice(build_wheel(tmp_path, files), tmp_path, chosen)

    def test_standard_library(self) -> None:
        """Code that people wrote holds as well."""
        chosen = Settings(
            comments=("directives", "todos"),
            docstrings=("sections", "doctests"),
            code=tuple(Code),
        )
        library = Path(sysconfig.get_paths()["stdlib"])
        # Every other module is enough, because this takes a while.
        for path in sorted(library.glob("*.py"))[::2]:
            with contextlib.suppress(CannotSlimError):
                once = slim_source(path.read_bytes(), chosen, target=TARGET)
                again = slim_source(once, chosen, target=TARGET)
                assert again == once, path.name


class TestDeterministic:
    """Only the wheel and the settings have a say in the result."""

    def test_same_bytes_wherever_it_runs(self, tmp_path: Path) -> None:
        """Not the time zone, the directory, nor the order of sets in Python."""
        wheel = build_wheel(tmp_path)
        results = set()
        for seed, zone in [("0", "UTC"), ("1", "Asia/Tokyo"), ("2", "America/Lima")]:
            directory = tmp_path / seed
            directory.mkdir()
            subprocess.run(
                [sys.executable, "-c", SLIM, wheel, directory],
                cwd=directory,
                env={**os.environ, "PYTHONHASHSEED": seed, "TZ": zone},
                check=True,
            )
            results.add((directory / wheel.name).read_bytes())
        assert len(results) == 1

    def test_same_contents_with_another_zlib(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Other systems compress differently, which may not change what is removed.

        This one doesn't compress at all, so the new wheel is even larger.
        """
        # What is random can't be compressed, and one comment saves little.
        noise = random.Random(1).randbytes(500).hex()
        wheel = build_wheel(tmp_path, {"greetings/a.py": f"x = '{noise}'  # a\n"})
        chosen = Settings(comments=("all",), keep=("greetings/tests",))
        here, _ = slim_twice(wheel, tmp_path / "here", chosen)

        turn_compression_off(monkeypatch)
        there, _ = slim_twice(wheel, tmp_path / "there", chosen)
        assert here.output is not None
        assert there.output is not None
        assert there.new_size > there.size > here.new_size
        assert read_wheel(there.output) == read_wheel(here.output)
        assert there.changed == here.changed

    def test_says_when_a_wheel_got_larger(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """That is rare, but nobody should have to find out by themselves."""
        wheel = build_wheel(tmp_path)
        turn_compression_off(monkeypatch)
        options = ["--comments", "all", "--keep", "greetings/tests"]
        assert main(["slim", str(wheel), "--dry-run", *options]) == 0
        assert "% larger." in capsys.readouterr().out

    def test_exact_result(self, tmp_path: Path) -> None:
        """The tests run on every system, and all of them have to give this."""
        extra = {
            "greetings/z.py": '"""Doc."""\r\nx = "é"  # note\r\n',
            "greetings/a.py": "def f():\n    '''Doc.'''\n",
        }
        report = slim_wheel(build_wheel(tmp_path, extra), tmp_path / "out", EVERYTHING)
        assert report.output is not None
        with zipfile.ZipFile(report.output) as archive:
            names = [n for n in archive.namelist() if n.startswith("greetings/")]
            assert archive.namelist()[-1] == RECORD
            dates = {info.date_time for info in archive.infolist()}
            assert archive.read("greetings/z.py") == 'x="é"\r\n'.encode()
            assert archive.read("greetings/a.py") == b"def f():\n pass\n"
        assert names == [
            "greetings/__init__.py",
            "greetings/cli.py",
            "greetings/core.py",
            "greetings/py.typed",
            "greetings/words.json",
            "greetings/z.py",
            "greetings/a.py",
        ]
        assert dates == {(2026, 1, 2, 3, 4, 6)}
