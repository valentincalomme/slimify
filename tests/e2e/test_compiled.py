"""Compare what slimify says about symbols with what `strip` removes."""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from slimify._compiled import find_symbols

CODE = (
    "static int twice(int x) { return 2 * x; }\nint run(int x) { return twice(x); }\n"
)


@pytest.mark.skipif(
    sys.platform != "linux" or not shutil.which("cc") or not shutil.which("strip"),
    reason="needs a compiler for Linux",
)
def test_symbols_are_what_strip_removes(
    tmp_path: Path, subtests: pytest.Subtests
) -> None:
    """A real library has far more in it than the ones that the other tests make."""
    source, library = tmp_path / "demo.c", tmp_path / "demo.so"
    source.write_text(CODE)
    subprocess.run(["cc", "-g", "-shared", "-fPIC", "-o", library, source], check=True)
    before = library.read_bytes()
    subprocess.run(["strip", library], check=True)
    after = library.read_bytes()
    found = find_symbols(before)
    with subtests.test("the size"):
        # Strip also removes the headers of the sections, their names, and padding.
        assert len(found) == pytest.approx(len(before) - len(after), abs=1500)
    with subtests.test("nothing is left"):
        assert len(found) > 1000, "the compiler added no symbols"
        assert find_symbols(after) == b""
