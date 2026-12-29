"""Fixtures for tests that install wheels."""

import os
import subprocess
import sys
import sysconfig
import venv
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import pytest


@dataclass(frozen=True)
class Environment:
    """A virtual environment that has nothing but pip."""

    root: Path

    def command(self, name: str) -> Path:
        """Return the path of a command."""
        if os.name == "nt":
            return self.root / "Scripts" / f"{name}.exe"
        return self.root / "bin" / name

    @property
    def site(self) -> Path:
        """Where packages are installed."""
        variables = {"base": str(self.root), "platbase": str(self.root)}
        return Path(sysconfig.get_path("purelib", "venv", variables))

    def pip(self, *arguments: str | Path) -> str:
        """Run pip without a network."""
        command: list[str | Path] = [self.command("python"), "-m", "pip", *arguments]
        return run(command, PIP_NO_INDEX="1", PIP_DISABLE_PIP_VERSION_CHECK="1")


def run(
    command: Sequence[str | Path], *, check: bool = True, **environment: str
) -> str:
    """Run a command, and return everything that it printed."""
    result = subprocess.run(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        env={**os.environ, "PYTHONUTF8": "1", "COLUMNS": "80", **environment},
        encoding="utf-8",
        check=False,
    )
    assert not check or result.returncode == 0, result.stdout
    return result.stdout


def run_python(site: Path, *arguments: str | Path, check: bool = True) -> str:
    """Run the Python of the tests, which has pytest, with the packages in `site`."""
    return run(
        [sys.executable, *arguments],
        check=check,
        PYTHONPATH=str(site),
        PYTHONDONTWRITEBYTECODE="1",
    )


@pytest.fixture(scope="session")
def environment(tmp_path_factory: pytest.TempPathFactory) -> Environment:
    """Create a virtual environment."""
    root = tmp_path_factory.mktemp("environment")
    venv.create(root, with_pip=True)
    return Environment(root)


@pytest.fixture(autouse=True)
def pip_prefix() -> None:
    """Let pip install, since these tests have environments of their own."""
