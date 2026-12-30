"""Rules for reading and slimming wheels, also odd or damaged ones."""

import contextlib
import csv
from pathlib import Path

from hypothesis import assume, given
from hypothesis import strategies as st

from slimify.inspection import InvalidWheelError, inspect_wheel
from slimify.makeup import measure_wheel
from slimify.settings import (
    Settings,
)
from slimify.slimming import slim_wheel
from tests.demo import RECORD, build_wheel, digest, read_wheel, written
from tests.properties.helpers import same_directory

NAMES = st.lists(
    st.sampled_from(
        [
            "demo",
            "tests",
            "docs",
            "include",
            "__pycache__",
            "x.data",
            "x.dist-info",
            "purelib",
            "data",
            "__init__.py",
            "test_a.py",
            "a.py",
            "a.pyc",
            "a.c",
            "README.md",
            "setup.py",
            'with, "quotes"',
            "é",
            ".",
            "..",
            "",
        ]
    ),
    min_size=1,
    max_size=4,
).map("/".join)
# A name that ends in a slash is a directory, which is not a part of the new wheel.
FILE_NAMES = NAMES.filter(lambda name: name and not name.endswith("/"))
CONTENTS = st.sampled_from(
    [
        "",
        "import demo.tests.test_a\n",
        "from . import a  # note\n",
        "from ...... import a\n",
        '"""Doc."""\nx = "README.md"\n',
        "def test_a(): ...\n",
        "print 'hello'",
        "\x00",
    ]
)
FILES = st.dictionaries(FILE_NAMES, CONTENTS, max_size=6)
SETTINGS = st.builds(
    Settings,
    comments=st.sampled_from([(), ("all",)]),
    docstrings=st.sampled_from([(), ("all",)]),
    keep=st.sampled_from([(), ("demo/tests",), ("*.py",)]),
    remove=st.sampled_from([(), ("*.md",), ("*",)]),
)


def is_readable(wheel: Path) -> bool:
    """Tell whether a wheel is refused with a clear error, or not."""
    try:
        inspect_wheel(wheel)
    except InvalidWheelError:
        return False
    return True


class TestWheels:
    """Wheels come from many tools, and some of them are odd or damaged."""

    @same_directory
    @given(FILES, SETTINGS)
    def test_any_wheel_stays_complete(
        self, tmp_path: Path, files: dict[str, str], chosen: Settings
    ) -> None:
        """Whatever is in it, only what the report says is gone, and RECORD is right."""
        wheel = build_wheel(tmp_path, files)
        assume(is_readable(wheel))
        before = read_wheel(wheel)
        report = slim_wheel(wheel, tmp_path / "out", chosen)
        new = written(report)
        after = read_wheel(new)

        assert report.new_size == new.stat().st_size <= report.size, (
            "the wheel became larger, or the report has the wrong size"
        )
        removed = {file.path for file in report.removed}
        assert after.keys() == before.keys() - removed, (
            "the report misses a file that is gone, or has one that is still there"
        )
        changed = {file.path for file in report.changed}
        assert {n for n in after if after[n] != before[n]} - {RECORD} == changed, (
            "the report names other modules than those that changed"
        )
        rows = csv.reader(after[RECORD].decode().splitlines())
        record = {name: (hashed, size) for name, hashed, size in rows}
        assert record.pop(RECORD) == ("", ""), "RECORD has no hash of itself"
        assert record == {
            name: (f"sha256={digest(data)}", str(len(data)))
            for name, data in after.items()
            if name != RECORD
        }, "RECORD does not match the files"
        assert slim_wheel(new, None, chosen).changed == (), (
            "slimming twice removes more"
        )

    @same_directory
    @given(FILES, SETTINGS)
    def test_parts_always_add_up(
        self, tmp_path: Path, files: dict[str, str], chosen: Settings
    ) -> None:
        """Every byte of a wheel is counted once."""
        wheel = build_wheel(tmp_path, files)
        assume(is_readable(wheel))
        makeup = measure_wheel(wheel, chosen)
        assert sum(part.size for part in makeup.parts) == wheel.stat().st_size, (
            "the sizes of the parts don't add up to the wheel"
        )
        installed = sum(len(data) for data in read_wheel(wheel).values())
        assert sum(part.installed_size for part in makeup.parts) == installed, (
            "the sizes after installing don't add up to the files"
        )
        report = inspect_wheel(wheel, chosen)
        assert not {file.path for file in report.flagged} & set(report.in_use), (
            "a file is unnecessary and in use at the same time"
        )

    @same_directory
    @given(st.data())
    def test_damaged_wheel_is_refused_or_read(
        self, tmp_path: Path, data: st.DataObject
    ) -> None:
        """A damaged file gives the error that is documented, and never another one."""
        wheel = build_wheel(tmp_path)
        content = bytearray(wheel.read_bytes())
        # The list of files is at the end, and most of what can go wrong is there.
        positions = st.integers(-1500, -1) | st.integers(0, len(content) - 1)
        for position in data.draw(st.lists(positions, min_size=1, max_size=4)):
            content[position] = data.draw(st.integers(0, 255))
        wheel.write_bytes(content)
        for action in (inspect_wheel, measure_wheel, slim_wheel):
            with contextlib.suppress(InvalidWheelError):
                action(wheel)
