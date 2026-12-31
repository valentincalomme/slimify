"""Build the same project with every backend on the page about build backends."""

import shutil
import tomllib
from pathlib import Path

import pytest

from slimify._advice import BACKENDS
from slimify._build import build_wheel
from slimify.inspection import Category, inspect_wheel
from slimify.settings import Settings
from slimify.slimming import slim_wheel
from slimify.verification import verify_wheel
from tests.demo import FILES, read_wheel
from tests.e2e.conftest import run

EXAMPLES = sorted((Path(__file__).parent / "backends").glob("*.toml"))
# The files are named after the package to install, which is not always the name that a
# backend writes in the wheel.
EXAMPLE_OF = {"uv": "uv_build", "poetry-core": "poetry", "pdm-backend": "pdm"}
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
    with subtests.test("slimify suggests the settings on the page"):
        advice = inspect_wheel(wheel).advice
        assert advice is not None, "there is no advice"
        if example.stem == "setuptools":
            assert advice.settings is None, "the page can say that it has settings"
        else:
            assert advice.settings is not None, f"none for {advice.generator}"
            _, _, shown = example.read_text(encoding="utf-8").partition("\n\n")
            assert advice.settings == shown.strip()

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
@pytest.mark.parametrize("name", BACKENDS)
def test_suggested_settings_work_without_src(
    tmp_path: Path, name: str, subtests: pytest.Subtests
) -> None:
    """A wheel doesn't tell where the package was, so they have to work anywhere."""
    example = Path(__file__).parent / "backends" / f"{EXAMPLE_OF.get(name, name)}.toml"
    system, _, _ = example.read_text(encoding="utf-8").partition("\n\n")
    project = write_project(tmp_path / "project", f"{system}\n")
    (project / "src" / "greetings").rename(project / "greetings")
    # PDM looks in src if it exists.
    (project / "src").rmdir()
    (project / "greetings" / "more" / "tests").mkdir(parents=True)
    for path in ("more/__init__.py", "more/tests/test_more.py", "Makefile"):
        (project / "greetings" / path).write_text("", encoding="utf-8")
    # Only uv has to be told that there is no src.
    flat = '\n[tool.uv.build-backend]\nmodule-root = ""\n' if name == "uv" else ""
    toml = project / "pyproject.toml"
    before = toml.read_text(encoding="utf-8")
    toml.write_text(before + flat, encoding="utf-8")

    def build(directory: Path) -> Path:
        run(["uv", "build", "--out-dir", directory, project])
        [wheel] = directory.glob("*.whl")
        return wheel

    wheel = build(tmp_path / "before")
    advice = inspect_wheel(wheel).advice
    assert advice is not None, "there is no advice"
    assert advice.settings is not None, f"no settings for {advice.generator}"
    settings = advice.settings
    if flat:
        settings = settings.replace("\n", '\nmodule-root = ""\n', 1)
    toml.write_text(f"{before}\n{settings}\n", encoding="utf-8")
    tidy = build(tmp_path / "after")
    with subtests.test("nothing unnecessary is left"):
        assert inspect_wheel(tidy).flagged == ()
    with subtests.test("everything else is still there"):
        unnecessary = {file.path for file in inspect_wheel(wheel).flagged}
        # uv also lists directories, and those with tests are gone.
        files, left = (
            {path for path in read_wheel(w) if not path.endswith("/")}
            for w in (wheel, tidy)
        )
        assert left == files - unnecessary


@pytest.mark.network
@pytest.mark.parametrize("example", EXAMPLES, ids=lambda path: path.stem)
def test_settings_leave_the_tests_out(
    tmp_path: Path, example: Path, subtests: pytest.Subtests
) -> None:
    """The settings on the page work, for Flit only by way of the sdist."""
    settings = example.read_text(encoding="utf-8")
    project = write_project(tmp_path / "project", settings)

    released = tmp_path / "released"
    uv = shutil.which("uv")
    assert uv is not None, "this test builds with uv"
    # Without --wheel, uv builds an sdist, and then the wheel from that sdist.
    run([uv, "build", "--out-dir", released, project])
    [wheel] = released.glob("*.whl")
    with subtests.test("wheel from an sdist"):
        assert find_tests(wheel) == []

    direct = tmp_path / "direct"
    direct.mkdir()
    tests = find_tests(build_wheel(project, direct))
    with subtests.test("wheel without an sdist"):
        if example.stem == "flit":
            assert tests, "the page can leave out the exception for Flit"
        else:
            assert tests == []
