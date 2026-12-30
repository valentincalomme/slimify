"""Tests for what a release shows, and for the tools that prepare it."""

import re
import tomllib
from pathlib import Path

import pytest

from slimify import __version__

ROOT = Path(__file__).parent.parent


def test_the_release_tool_knows_the_current_version() -> None:
    """It replaces the version in pyproject.toml, so an old one is never found."""
    settings = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    current = settings["tool"]["bumpversion"]["current_version"]
    assert current == __version__, (
        "pyproject.toml and slimify/__init__.py name different versions, "
        "so change it with `just release` only"
    )


@pytest.mark.parametrize("name", ["README.md", "CHANGELOG.md"])
def test_links_also_work_outside_the_repository(name: str) -> None:
    """PyPI shows the README and GitHub releases show the changelog."""
    text = (ROOT / name).read_text(encoding="utf-8")
    relative = re.findall(r"\]\((?!https://)[^)]*\)", text)
    assert relative == [], f"{name} needs full links that start with https://"
