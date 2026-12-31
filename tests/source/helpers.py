"""Slim a piece of code, for the tests in this folder."""

from pathlib import PurePosixPath

from slimify._source import slim_source
from slimify._target import ANYWHERE, Target
from slimify.settings import Settings


def slim(
    source: str,
    *,
    comments: tuple[str, ...] = (),
    docstrings: tuple[str, ...] = (),
    code: tuple[str, ...] = (),
    path: str = "demo/core.py",
    target: Target = ANYWHERE,
) -> str:
    """Slim a source with these settings."""
    settings = Settings(comments, docstrings, code)
    new = slim_source(source.encode(), settings, PurePosixPath(path), target=target)
    return new.decode()


def without_comments(source: str) -> str:
    """Remove comments only."""
    return slim(source, comments=("all",))
