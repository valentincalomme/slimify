"""Slim slimify with slimify, and check that the result is still slimify."""

from pathlib import Path

import pytest

from slimify.settings import Settings
from slimify.slimming import slim_wheel
from slimify.verification import verify_wheel
from tests.e2e.conftest import Environment, run, run_python

ROOT = Path(__file__).parents[2]


@pytest.fixture(scope="module")
def wheel(environment: Environment, tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Build the wheel of slimify from this repository."""
    directory = tmp_path_factory.mktemp("dist")
    python = environment.command("python")
    # This downloads the build backend.
    run([python, "-m", "pip", "wheel", "--no-deps", "-w", directory, ROOT])
    [path] = directory.iterdir()
    return path


@pytest.mark.slow
@pytest.mark.network
@pytest.mark.parametrize("docstrings", ["sections,doctests", "all"])
def test_slimmed_slimify_still_works(
    tmp_path: Path,
    environment: Environment,
    wheel: Path,
    docstrings: str,
    subtests: pytest.Subtests,
) -> None:
    """The slimmed copy can do everything that the original can."""
    settings = Settings(comments=("all",), docstrings=tuple(docstrings.split(",")))
    report = slim_wheel(wheel, tmp_path / "slimmed", settings)
    assert report.output is not None, "no wheel was written"
    with subtests.test("the wheel is smaller"):
        assert report.new_size < report.size
    with subtests.test("no module was skipped"):
        assert report.skipped == ()
    with subtests.test("every module does the same"):
        assert verify_wheel(wheel, report.output).differences == ()

    site = tmp_path / "site"
    environment.pip("install", "--no-deps", "--target", site, report.output)
    origin = run_python(site, "-c", "import slimify; print(slimify.__file__)")
    assert Path(origin.strip()).is_relative_to(site), "another copy was tested"

    options = ["--comments", "all", "--docstrings", docstrings]
    output = tmp_path / "again"
    with subtests.test("it slims its own wheel to the very same file"):
        run_python(site, "-m", "slimify", "slim", wheel, "-o", output, *options)
        again = (output / wheel.name).read_bytes()
        assert again == report.output.read_bytes(), "the wheels differ"

    ignored = [f"--rootdir={ROOT}", f"--ignore={ROOT / 'tests' / 'e2e'}"]
    config = ROOT / ".config" / "pytest.toml"
    options = ["-c", config, "-q", "-p", "no:cacheprovider", "-n", "auto"]
    with subtests.test("it passes its own tests"):
        run_python(site, "-m", "pytest", *options, *ignored, ROOT / "tests")
