"""Slim a piece of code, for the tests in this folder."""

from pathlib import PurePosixPath

from slimify._source import slim_source
from slimify.settings import Settings


def slim(
    source: str,
    *,
    comments: tuple[str, ...] = (),
    docstrings: tuple[str, ...] = (),
    path: str = "demo/core.py",
) -> str:
    """Slim a source with these settings."""
    settings = Settings(comments, docstrings)
    return slim_source(source.encode(), settings, PurePosixPath(path)).decode()


def without_comments(source: str) -> str:
    """Remove comments only."""
    return slim(source, comments=("all",))
