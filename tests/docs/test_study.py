"""Tests for the study of popular packages, without the internet."""

import io
import json
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from docs import study
from slimify.dependencies import DependencyError
from tests.demo import build_wheel

POPULAR = {
    "last_update": "2026-12-01 10:00:00",
    "rows": [
        {"project": "greetings", "download_count": 1000},
        {"project": "sources-only", "download_count": 10},
    ],
}


@pytest.fixture
def results(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Measure two packages, of which one has no wheel."""

    def download(name: str, directory: Path) -> Path:
        if name == "sources-only":
            message = "no wheel"
            raise DependencyError(message)
        return build_wheel(directory)

    path = tmp_path / "study.json"
    monkeypatch.setattr(study, "RESULTS", path)
    monkeypatch.setattr(study, "download_wheel", download)
    # Another process would not have these replacements.
    monkeypatch.setattr(study, "ProcessPoolExecutor", ThreadPoolExecutor)
    monkeypatch.setattr(
        "urllib.request.urlopen",
        lambda *_, **__: io.BytesIO(json.dumps(POPULAR).encode()),
    )
    study.main()
    return path


def test_each_step_removes_more(results: Path) -> None:
    """The sizes in the file go down from left to right."""
    [package, _] = json.loads(results.read_text(encoding="utf-8"))["packages"]
    sizes = [package[step] for step in ("size", *study.STEPS)]
    assert is_falling(sizes), sizes


def is_falling(sizes: Iterable[int]) -> bool:
    """Tell whether each size is smaller than the one before it."""
    sizes = list(sizes)
    return sizes == sorted(set(sizes), reverse=True)


@pytest.mark.usefixtures("results")
def test_the_page_gets_totals(subtests: pytest.Subtests) -> None:
    """They are worked out from the file, so the page has no numbers of its own."""
    found = study.read_results()
    [package] = found["packages"]
    with subtests.test("a package without a wheel is only counted"):
        assert found["without_wheel"] == 1
    with subtests.test("the version comes from the wheel"):
        assert package["version"] == "1.0"
    with subtests.test("traffic is size times downloads"):
        assert found["traffic"] == package["size"] * 1000
    with subtests.test("the share of one package is that of all"):
        assert found["steps"]["files"]["share"] == pytest.approx(
            package["shares"]["files"]
        )
    with subtests.test("better compression is told apart"):
        assert 0 <= found["recompressed"] < 1
