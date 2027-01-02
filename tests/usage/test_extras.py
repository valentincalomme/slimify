"""Build and install the examples of the page about optional parts."""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tests.e2e.conftest import run

EXAMPLES = Path(__file__).parent / "extras"
CHARTS = """\
def draw_bars(numbers: dict[str, int]) -> str:
    return "\\n".join(f"{name} {'#' * n}" for name, n in numbers.items())
"""
DRAW = "from shelf.reports import draw_loans; print(draw_loans({'Emma': 3}))"


def read(name: str) -> str:
    """Return the text of an example."""
    return (EXAMPLES / name).read_text(encoding="utf-8")


def find_uv() -> str:
    """Return the uv that runs these tests."""
    uv = shutil.which("uv")
    assert uv is not None, "this test builds with uv"
    return uv


def build(project: Path, charts: str) -> Path:
    """Write the workspace, and return the directory with a wheel of each package."""
    member = project / "packages" / "shelf-charts"
    files = {
        project / "pyproject.toml": read("library.toml"),
        project / "src" / "shelf" / "__init__.py": "",
        project / "src" / "shelf" / "reports.py": read("reports.txt"),
        member / "pyproject.toml": charts,
        member / "src" / "shelf_charts" / "__init__.py": CHARTS,
    }
    for path, content in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    dist = project / "dist"
    run([find_uv(), "build", "--all-packages", "--wheel", "--out-dir", dist, project])
    return dist


def install(package: str, dist: Path, site: Path) -> subprocess.CompletedProcess[str]:
    """Install a package from the wheels that were built, and from nowhere else."""
    command = [find_uv(), "pip", "install", "--no-index", "--find-links", dist]
    command += ["--python", sys.executable, "--target", site, package]
    return subprocess.run(command, capture_output=True, encoding="utf-8", check=False)


def draw(site: Path) -> subprocess.CompletedProcess[str]:
    """Draw a chart with what is installed in a directory."""
    code = f"import sys; sys.path.insert(0, {str(site)!r}); {DRAW}"
    command = [sys.executable, "-I", "-c", code]
    return subprocess.run(command, capture_output=True, encoding="utf-8", check=False)


@pytest.mark.network
def test_people_choose_what_they_install(
    tmp_path: Path, subtests: pytest.Subtests
) -> None:
    """The charts only come along for those who ask for them."""
    dist = build(tmp_path / "project", read("charts.toml"))
    small, full = tmp_path / "small", tmp_path / "full"
    for package, site in (("shelf", small), ("shelf[charts]", full)):
        result = install(package, dist, site)
        assert result.returncode == 0, result.stderr

    with subtests.test("most people get a smaller package"):
        assert not (small / "shelf_charts").exists()
    with subtests.test("whoever misses the charts reads how to get them"):
        assert "pip install 'shelf[charts]'" in draw(small).stderr
    with subtests.test("the extra brings the charts"):
        assert draw(full).stdout == "Emma ###\n"


@pytest.mark.network
def test_a_forgotten_version_is_found(tmp_path: Path) -> None:
    """Uv locks and builds packages that don't fit together, but can't install them."""
    newer = read("charts.toml").replace('version = "1.4.0"', 'version = "1.5.0"')
    dist = build(tmp_path / "project", newer)
    result = install("shelf[charts]", dist, tmp_path / "site")
    assert result.returncode != 0, "two versions that don't fit were installed"
    assert "shelf-charts" in result.stderr


def test_another_missing_package_keeps_its_own_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Advice to install the extra doesn't help if the extra itself is broken."""
    (tmp_path / "shelf_charts.py").write_text("import not_there", encoding="utf-8")
    monkeypatch.syspath_prepend(tmp_path)
    names: dict[str, object] = {}
    exec(read("reports.txt"), names)
    draw_loans = names["draw_loans"]
    assert callable(draw_loans), "the example defines another function"
    with pytest.raises(ModuleNotFoundError, match="not_there"):
        draw_loans({})
