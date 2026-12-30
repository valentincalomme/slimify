"""Fixtures for tests that run a command."""

from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

import pytest

from slimify.cli import main
from tests.demo import build_wheel


class Result(NamedTuple):
    """What a command leaves behind."""

    code: int
    out: str
    err: str


Slimify = Callable[..., Result]


@pytest.fixture
def slimify(capsys: pytest.CaptureFixture[str]) -> Slimify:
    """Return a function that runs slimify with these arguments."""

    def run(*arguments: str | Path) -> Result:
        capsys.readouterr()
        code = main([str(argument) for argument in arguments])
        return Result(code, *capsys.readouterr())

    return run


@pytest.fixture
def wheel(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Build the example wheel, and work in the directory that has `dist`."""
    monkeypatch.chdir(tmp_path)
    return build_wheel(Path("dist"))


@pytest.fixture
def index(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Return a directory where pip finds packages, and nowhere else."""
    monkeypatch.setenv("PIP_NO_INDEX", "1")
    monkeypatch.setenv("PIP_FIND_LINKS", str(tmp_path / "index"))
    return tmp_path / "index"
