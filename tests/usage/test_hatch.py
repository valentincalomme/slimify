"""Build the project on the page about Hatch, as pip and uv do it."""

import re
import shutil
import tarfile
from pathlib import Path

import pytest

from slimify.verification import verify_wheel
from tests.demo import FILES, read_wheel
from tests.e2e.conftest import run

ROOT = Path(__file__).parents[2]
EXAMPLE = Path(__file__).parent / "hatch" / "pyproject.toml"
TESTS = "greetings/tests/test_core.py"


def write_project(directory: Path) -> None:
    """Write the project, which gets slimify from this repository and not from PyPI."""
    for name, text in FILES.items():
        if name.startswith("greetings/"):
            path = directory / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
    settings, count = re.subn(
        r'"slimify >= [^"]+"',
        f'"slimify @ {ROOT.as_uri()}"',
        EXAMPLE.read_text(encoding="utf-8"),
    )
    assert count == 1, "the example doesn't ask for slimify"
    (directory / "pyproject.toml").write_text(settings, encoding="utf-8")


@pytest.mark.network
def test_builds_a_small_wheel(tmp_path: Path, subtests: pytest.Subtests) -> None:
    """One command gives a complete sdist and a slimmed wheel."""
    project, dist, original = tmp_path / "project", tmp_path / "dist", tmp_path / "full"
    write_project(project)
    uv = shutil.which("uv")
    assert uv is not None, "this test builds with uv"

    run([uv, "build", "--out-dir", dist, project])
    [wheel] = dist.glob("*.whl")
    [sdist] = dist.glob("*.tar.gz")
    files = read_wheel(wheel)
    with subtests.test("the wheel has no tests"):
        assert TESTS not in files
    with subtests.test("the settings are used"):
        assert b"always UTF-8" not in files["greetings/core.py"]
    with subtests.test("the sdist still has the tests"), tarfile.open(sdist) as archive:
        assert f"greetings-1.0/{TESTS}" in archive.getnames()

    command = [uv, "build", "--wheel", "--out-dir", original, project]
    run(command, HATCH_BUILD_NO_HOOKS="true")
    with subtests.test("the original can be built to compare with"):
        assert TESTS in read_wheel(original / wheel.name)
    with subtests.test("every module does the same"):
        result = verify_wheel(original / wheel.name, wheel)
        assert result.compared
        assert result.differences == ()
