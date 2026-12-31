"""Build the same project with every backend on the page about build backends."""

import tomllib
from pathlib import Path

import pytest

from slimify._build import build_wheel
from slimify.inspection import Category, inspect_wheel
from slimify.settings import Settings
from slimify.slimming import slim_wheel
from slimify.verification import verify_wheel
from tests.demo import FILES

EXAMPLES = sorted((Path(__file__).parent / "backends").glob("*.toml"))
PROJECT = """
[project]
name = "greetings"
version = "1.0"
description = "Greet people in several languages."
requires-python = ">=3.11"
scripts = { greet = "greetings.cli:main" }
"""


def write_project(directory: Path, settings: str) -> Path:
    """Write a project that has its tests inside the package."""
    for name, text in FILES.items():
        if name.startswith("greetings/"):
            path = directory / "src" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
    (directory / "pyproject.toml").write_text(settings + PROJECT, encoding="utf-8")
    return directory


def find_tests(wheel: Path) -> list[str]:
    """Return the tests that slimify finds."""
    flagged = inspect_wheel(wheel).flagged
    return [file.path for file in flagged if file.category is Category.TESTS]


@pytest.mark.network
@pytest.mark.parametrize("example", EXAMPLES, ids=lambda path: path.stem)
def test_slims_the_wheel_of_any_backend(
    tmp_path: Path, example: Path, subtests: pytest.Subtests
) -> None:
    """Without settings the tests are in the wheel, and slimify removes them."""
    system = tomllib.loads(example.read_text(encoding="utf-8"))["build-system"]
    # A list of texts looks the same in TOML and in Python.
    settings = f"""\
[build-system]
requires = {system["requires"]}
build-backend = "{system["build-backend"]}"
"""
    dist = tmp_path / "dist"
    dist.mkdir()
    wheel = build_wheel(write_project(tmp_path / "project", settings), dist)
    with subtests.test("the backend adds the tests"):
        assert "greetings/tests/test_core.py" in find_tests(wheel)

    slimmed = tmp_path / "slimmed"
    report = slim_wheel(wheel, slimmed, Settings(comments=("all",)))
    assert report.output is not None, "no wheel was written"
    with subtests.test("the new wheel is smaller"):
        assert report.new_size < report.size
    with subtests.test("the new wheel has no unnecessary files"):
        assert inspect_wheel(report.output).flagged == ()
    with subtests.test("every module does the same"):
        assert verify_wheel(wheel, report.output).differences == ()


@pytest.mark.network
@pytest.mark.parametrize("example", EXAMPLES, ids=lambda path: path.stem)
def test_settings_leave_the_tests_out(tmp_path: Path, example: Path) -> None:
    """The settings on the page work, also those of Flit, which are for the sdist."""
    settings = example.read_text(encoding="utf-8")
    dist = tmp_path / "dist"
    dist.mkdir()
    wheel = build_wheel(write_project(tmp_path / "project", settings), dist)
    assert find_tests(wheel) == []
