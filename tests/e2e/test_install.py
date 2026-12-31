"""Install the example wheel before and after slimming, and compare what it does."""

import zipfile
from pathlib import Path

import pytest

from slimify.settings import Code, Settings
from slimify.slimming import slim_wheel
from slimify.verification import verify_wheel
from tests.demo import FILES, build_wheel
from tests.e2e.conftest import Environment, run, run_python


def behaviour(environment: Environment, wheel: Path, tests: Path) -> dict[str, str]:
    """Install a wheel, and use it in every way that it offers."""
    environment.pip("install", "--force-reinstall", wheel)
    greet = environment.command("greet")
    # On Windows the tests can be on another drive, where pytest finds no root itself.
    options = ["-q", "-p", "no:cacheprovider", f"--rootdir={tests.parent}"]
    run_python(environment.site, "-m", "pytest", *options, tests)
    return {
        "greeting": run([greet, "Ada", "--language", "fr"]),
        "help": run([greet, "--help"]),
        # A traceback shows line numbers, and the code on those lines.
        "error": run([greet, "Ada", "--language", "xx"], check=False),
    }


@pytest.fixture
def package_tests(tmp_path: Path) -> Path:
    """Write the tests of the package to a file, since slimming removes them."""
    path = tmp_path / "test_greetings.py"
    path.write_text(FILES["greetings/tests/test_core.py"], encoding="utf-8")
    return path


@pytest.mark.parametrize(
    "docstrings",
    [
        pytest.param((), id="docstrings stay"),
        pytest.param(("sections", "doctests"), id="docstrings are trimmed"),
        pytest.param(("all",), id="docstrings go"),
    ],
)
@pytest.mark.parametrize(
    "comments",
    [pytest.param((), id="comments stay"), pytest.param(("all",), id="comments go")],
)
@pytest.mark.parametrize(
    "code",
    [
        pytest.param((), id="code stays"),
        # Tracebacks show the other two kinds: the code on a line, and its number.
        pytest.param(
            tuple(kind for kind in Code if kind not in {Code.SPACES, Code.LINES}),
            id="code goes",
        ),
    ],
)
def test_slimmed_wheel_does_the_same(
    tmp_path: Path,
    environment: Environment,
    package_tests: Path,
    comments: tuple[str, ...],
    docstrings: tuple[str, ...],
    code: tuple[str, ...],
    subtests: pytest.Subtests,
) -> None:
    """Someone who installs the slimmed wheel can't tell the difference."""
    wheel = build_wheel(tmp_path / "dist")
    expected = behaviour(environment, wheel, package_tests)
    tests = environment.site / "greetings" / "tests"
    with subtests.test("the original works, and has tests"):
        assert expected["greeting"] == "Bonjour, Ada!  #3\n"
        assert "Print a greeting." in expected["help"]
        assert "ValueError: unknown language" in expected["error"]
        assert tests.exists(), "the tests were not installed"

    settings = Settings(comments, docstrings, code)
    slimmed = slim_wheel(wheel, tmp_path / "slimmed", settings).output
    assert slimmed is not None, "no wheel was written"
    with subtests.test("the wheel is smaller"):
        assert slimmed.stat().st_size < wheel.stat().st_size
    with subtests.test("commands, errors and tests are the same"):
        assert behaviour(environment, slimmed, package_tests) == expected
    with subtests.test("its tests are not installed"):
        assert not tests.exists(), "the tests were installed"
    with subtests.test("slimify finds no difference either"):
        assert verify_wheel(wheel, slimmed).differences == ()

    # pip only finds everything back if RECORD is right.
    with subtests.test("pip can remove all of it"):
        environment.pip("check")
        environment.pip("uninstall", "--yes", "greetings")
        assert not tests.parent.exists(), "the package was left behind"
        assert not environment.command("greet").exists(), "the command was left behind"


def test_slimmed_wheel_is_a_healthy_archive(tmp_path: Path) -> None:
    """Every checksum in the zip file is right."""
    report = slim_wheel(build_wheel(tmp_path), tmp_path / "slimmed")
    assert report.output is not None, "no wheel was written"
    with zipfile.ZipFile(report.output) as archive:
        assert archive.testzip() is None, "this file is damaged"
