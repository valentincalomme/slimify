"""Shared fixtures."""

import os
import zipfile
from collections.abc import Callable, Mapping
from pathlib import Path

import pytest
from hypothesis import settings

# A slow computer is not a bug, so no example has a time limit. In CI the examples are
# the same every time, so that a pull request only fails because of its own changes.
# `just explore` looks further, with new examples each time.
settings.register_profile("default", deadline=None)
settings.register_profile("ci", deadline=None, derandomize=True)
settings.register_profile("explore", deadline=None, max_examples=5000)
settings.load_profile("ci" if "CI" in os.environ else "default")

MakeWheel = Callable[[Mapping[str, str]], Path]


@pytest.fixture
def make_wheel(tmp_path: Path) -> MakeWheel:
    """Return a function that builds a wheel from a mapping of paths to contents."""

    def make(files: Mapping[str, str]) -> Path:
        wheel = tmp_path / "demo-1.0-py3-none-any.whl"
        with zipfile.ZipFile(wheel, "w", zipfile.ZIP_DEFLATED) as archive:
            for path, content in files.items():
                archive.writestr(path, content)
            archive.writestr("demo-1.0.dist-info/METADATA", "Name: demo\n")
        return wheel

    return make


@pytest.fixture
def index(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Return a directory where pip finds packages, and nowhere else."""
    monkeypatch.setenv("PIP_NO_INDEX", "1")
    monkeypatch.setenv("PIP_FIND_LINKS", str(tmp_path / "index"))
    monkeypatch.setenv("PIP_CONFIG_FILE", str(tmp_path / "none"))
    return tmp_path / "index"


@pytest.fixture(autouse=True)
def no_forced_colors(monkeypatch: pytest.MonkeyPatch) -> None:
    """Leave colours to the tests, whatever the person who runs them prefers."""
    for name in ("NO_COLOR", "FORCE_COLOR", "TERM"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture(autouse=True)
def pip_prefix(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep pip away from the environment of the tests.

    Slimify only asks pip what it would install. If a mistake makes that a real
    installation, it ends up here.
    """
    monkeypatch.setenv("PIP_PREFIX", str(tmp_path / "pip"))
