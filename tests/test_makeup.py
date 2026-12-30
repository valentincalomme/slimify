"""Tests for measuring what a wheel is made of."""

import zipfile
import zlib
from pathlib import Path

import pytest

from slimify import makeup as makeup_module
from slimify._source import split_source
from slimify.inspection import Category
from slimify.makeup import (
    Kind,
    LargeFile,
    Part,
    _compressed_size,
    measure_wheel,
)
from slimify.settings import Settings
from tests.demo import build_wheel


def parts_of(wheel: Path, settings: Settings | None = None) -> dict[str, Part]:
    """Return the parts by name."""
    return {part.kind.value: part for part in measure_wheel(wheel, settings).parts}


class TestParts:
    """Every byte of a wheel belongs to one part, so the parts add up."""

    def test_add_up_to_the_wheel(
        self, tmp_path: Path, subtests: pytest.Subtests
    ) -> None:
        """Every byte is counted once."""
        wheel = build_wheel(tmp_path)
        makeup = measure_wheel(wheel)
        with subtests.test("size of the wheel"):
            assert makeup.size == wheel.stat().st_size
            assert sum(part.size for part in makeup.parts) == makeup.size
        with subtests.test("size after installing"):
            installed = sum(part.installed_size for part in makeup.parts)
            assert installed == makeup.installed_size
        sizes = [part.size for part in makeup.parts]
        with subtests.test("no part is negative"):
            assert min(sizes) >= 0
        with subtests.test("the largest part comes first"):
            assert sizes == sorted(sizes, reverse=True)

    @pytest.mark.parametrize(
        ("path", "kind"),
        [
            ("greetings/fast.cpython-312-x86_64-linux-gnu.so", Kind.COMPILED),
            ("greetings.libs/libx-1a2b.so.3", Kind.COMPILED),
            ("greetings/fast.pyd", Kind.COMPILED),
            ("greetings/fast.dll.txt", Kind.DATA),
            ("greetings/core.pyi", Kind.STUBS),
            ("greetings/model.bin", Kind.DATA),
            ("greetings-1.0.data/scripts/run.py", Kind.DATA),
            ("greetings-1.0.dist-info/licenses/LICENSE.py", Kind.METADATA),
            ("greetings/tests/more.csv", Category.TESTS),
            ("greetings/__pycache__/core.pyc", Category.BYTECODE),
        ],
    )
    def test_count_a_file_once(
        self,
        tmp_path: Path,
        path: str,
        kind: Kind | Category,
        subtests: pytest.Subtests,
    ) -> None:
        """A file adds its size to one part, and one file to its count."""
        data = bytes(range(256)) * 20
        before = parts_of(build_wheel(tmp_path / "a"))
        after = parts_of(build_wheel(tmp_path / "b", {path: data}))
        count = before[kind].files if kind in before else 0
        size = before[kind].installed_size if kind in before else 0
        with subtests.test("number of files"):
            assert after[kind].files == count + 1
        with subtests.test("size"):
            assert after[kind].installed_size - size >= len(data)

    def test_are_exact(self, tmp_path: Path, subtests: pytest.Subtests) -> None:
        """In a wheel without compression, every number can be worked out by hand."""
        wheel = tmp_path / "demo-1.0-py3-none-any.whl"
        module = '"""Doc."""\n# a\nx = 1  # b\n'
        with zipfile.ZipFile(wheel, "w") as archive:
            archive.writestr("demo-1.0.dist-info/METADATA", "Name: demo")
            # The last one has no comments, but its docstring counts.
            for name in ("a.py", "b.py", "c.py"):
                archive.writestr(name, module if name != "c.py" else '"""Doc."""\n')
            archive.writestr("one.bin", b"12345")
            archive.writestr("two.pyi", b"12345")
        makeup = measure_wheel(wheel)
        parts = {part.kind: part for part in makeup.parts}

        with subtests.test("the wheel is named"):
            assert makeup.wheel == wheel
        with subtests.test("files and sizes after installing"):
            assert {
                kind: (part.files, part.installed_size) for kind, part in parts.items()
            } == {
                Kind.CODE: (3, 2 * len("\n\nx = 1\n") + 1),
                Kind.COMMENTS: (2, 2 * len("# a  # b")),
                Kind.DOCSTRINGS: (3, 3 * len('"""Doc."""')),
                Kind.DATA: (1, 5),
                Kind.STUBS: (1, 5),
                Kind.METADATA: (1, len("Name: demo")),
            }
        # A zip file has two headers for each file, with its name in both
        headers = 30 + 46
        with subtests.test("sizes in the wheel"):
            size = 5 + headers + 2 * len("one.bin")
            assert parts[Kind.DATA].size == parts[Kind.STUBS].size == size
        with subtests.test("parts of the same size are sorted by name"):
            kinds = list(parts)
            assert kinds.index(Kind.DATA) == kinds.index(Kind.STUBS) - 1
        with subtests.test("largest file"):
            path = "demo-1.0.dist-info/METADATA"
            size = 10 + headers + 2 * len(path)
            assert makeup.largest[0] == LargeFile(path, size, len("Name: demo"))

    def test_follow_the_settings(self, tmp_path: Path) -> None:
        """Tests that the user keeps are not counted as unnecessary."""
        wheel = build_wheel(tmp_path)
        assert Category.TESTS in parts_of(wheel), "the example needs tests"
        kept = parts_of(wheel, Settings(keep=("greetings/tests",)))
        assert Category.TESTS not in kept


class TestLargestFiles:
    """The largest files are where a maintainer looks first."""

    def test_are_listed_from_large_to_small(
        self, tmp_path: Path, subtests: pytest.Subtests
    ) -> None:
        """The list is short, so that it fits in a report."""
        wheel = build_wheel(tmp_path, {"greetings/big.bin": bytes(range(256)) * 90})
        largest = measure_wheel(wheel).largest
        with subtests.test("five at most"):
            assert len(largest) == 5
        with subtests.test("largest first"):
            sizes = [file.size for file in largest]
            assert sizes == sorted(sizes, reverse=True)
        with subtests.test("a large file is one of them"):
            assert "greetings/big.bin" in [file.path for file in largest]


class TestDividingCode:
    """A module counts for its code, its comments and its docstrings."""

    def test_adds_to_each_of_the_three(self, tmp_path: Path) -> None:
        """A module counts for its code, its comments and its docstrings."""
        text = "a b c d e f g h i j k l m n o p q r s t u v w x y z " * 3
        source = f'"""{text}"""\nx = 1  # {text[::-1]}\n'
        before = parts_of(build_wheel(tmp_path / "a"))
        after = parts_of(build_wheel(tmp_path / "b", {"greetings/new.py": source}))
        growth = {
            kind: after[kind].installed_size - before[kind].installed_size
            for kind in (Kind.CODE, Kind.COMMENTS, Kind.DOCSTRINGS)
        }
        assert growth == {
            Kind.CODE: len("\nx = 1\n"),
            Kind.COMMENTS: len(f"  # {text[::-1]}"),
            Kind.DOCSTRINGS: len(f'"""{text}"""'),
        }

    @pytest.mark.parametrize(
        "source",
        [
            pytest.param(b"print 'hello'  # x", id="Python 2"),
            pytest.param(b"x = 1\ry = 2  # x", id="line endings of old Macs"),
        ],
    )
    def test_counts_code_that_can_not_be_parsed_as_code(
        self, tmp_path: Path, source: bytes
    ) -> None:
        """It can't be divided, but it is counted."""
        assert split_source(source) is None, "the example can be divided"
        before = parts_of(build_wheel(tmp_path / "a"))[Kind.CODE]
        wheel = build_wheel(tmp_path / "b", {"greetings/old.py": source})
        after = parts_of(wheel)[Kind.CODE]
        assert after.installed_size == before.installed_size + len(source)

    def test_split_takes_comments_and_docstrings_away(
        self, subtests: pytest.Subtests
    ) -> None:
        """Licences and help of commands count too, although slimming keeps them."""
        source = (
            b"# Copyright Ada\n"
            b'"""Doc."""\r\n'
            b"@app.command\n"
            b"def \xc3\xa9():\n"
            b'    """Help\n    text."""; x = "# no"\n'
        )
        split = split_source(source)
        assert split is not None
        with subtests.test("without comments"):
            assert b"Copyright" not in split[1]
            assert b"Help" in split[1]
        with subtests.test("without docstrings too"):
            code = b'@app.command def \xc3\xa9(): ; x = "# no"'
            assert split[2].split() == code.split()
        with subtests.test("that saves something after compression"):
            assert len(zlib.compress(split[2])) < len(zlib.compress(split[1]))

    def test_several_docstrings_do_not_move_each_other(self) -> None:
        """Taking one out doesn't move the next one."""
        source = b"""# coding: latin-1
def f():
    '''One
    more.'''
def g():
    'Two \xe9.'; x = 1
"""
        split = split_source(source)
        assert split is not None
        assert split[1] == source.replace(b"# coding: latin-1", b""), (
            "the comment is not gone, or something else is"
        )
        assert split[2] == b"\ndef f():\n    \ndef g():\n    ; x = 1\n", (
            "the docstrings are not gone, or something else is"
        )


class TestCompressedSizes:
    """Sizes are those inside the zip file, not those on disk."""

    def test_have_no_header(self) -> None:
        """A zip file stores the data without the header and checksum of zlib."""
        assert _compressed_size(b"x" * 100) == len(zlib.compress(b"x" * 100)) - 6

    def test_are_never_negative(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A part is never negative, even if compression works out badly."""
        monkeypatch.setattr(makeup_module, "_compressed_size", lambda data: -len(data))
        parts = parts_of(build_wheel(tmp_path))
        assert parts[Kind.COMMENTS].size == parts[Kind.DOCSTRINGS].size == 0
