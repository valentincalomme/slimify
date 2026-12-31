"""Find the comments that a wheel still holds."""

import os
from dataclasses import dataclass
from pathlib import Path

from slimify._progress import track
from slimify._source import CannotSlimError
from slimify._source import find_comments as find_in_source
from slimify.inspection import open_wheel
from slimify.settings import Settings

__all__ = ["Comment", "CommentReport", "find_comments"]

# Slimming leaves type stubs alone, but whoever downloads the wheel can read them too.
SUFFIXES = frozenset({".py", ".pyi"})


@dataclass(frozen=True)
class Comment:
    """A comment in a wheel."""

    path: str
    line: int
    text: str


@dataclass(frozen=True)
class CommentReport:
    """The comments of a wheel that the settings forbid."""

    wheel: Path
    comments: tuple[Comment, ...]
    unreadable: tuple[str, ...]
    """Modules that this Python version can't read, so they may hold comments too."""


def find_comments(
    wheel: str | os.PathLike[str], settings: Settings | None = None
) -> CommentReport:
    """Find the comments in modules and type stubs that `forbid_comments` asks for.

    Files that look unnecessary are left out, because they have to go anyway. So are
    those in `keep`, which someone chose to share.

    Raises `InvalidWheelError` if the file is not a wheel, and `OSError` if it
    can't be opened.
    """
    settings = settings or Settings(forbid_comments=("all",))
    comments: list[Comment] = []
    unreadable: list[str] = []
    with open_wheel(wheel, settings) as contents:
        skipped = {file.path for file in contents.report().flagged} | contents.kept
        for name, path in track(contents.installed.items(), "Looking for comments"):
            if name in skipped or path.suffix not in SUFFIXES:
                continue
            kinds = settings.for_file(path).forbid_comments
            if not kinds:
                continue
            source = contents.archive.read(name)
            try:
                found = find_in_source(source, kinds)
            except CannotSlimError:
                unreadable.append(name)
                continue
            comments += [Comment(name, line, text) for line, text in found.items()]
    return CommentReport(Path(wheel), tuple(comments), tuple(unreadable))
