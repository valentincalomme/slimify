"""Tests for what a release shows, and for the tools that prepare it."""

import re
import tomllib
from pathlib import Path

import pytest

from slimify import __version__

ROOT = Path(__file__).parent.parent


def test_the_version_is_the_same_everywhere() -> None:
    """The tool that changes the version looks for the one in pyproject.toml."""
    settings = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert settings["tool"]["bumpversion"]["current_version"] == __version__


@pytest.mark.parametrize("name", ["README.md", "CHANGELOG.md"])
def test_links_also_work_outside_the_repository(name: str) -> None:
    """PyPI shows the README and GitHub releases show the changelog."""
    text = (ROOT / name).read_text(encoding="utf-8")
    assert re.findall(r"\]\((?!https://)[^)]*\)", text) == []
