"""Compare what two versions of a wheel are made of."""

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from slimify.inspection import Category, InvalidWheelError, entry_size, open_wheel
from slimify.makeup import Kind, Makeup, measure_wheel
from slimify.settings import Settings

__all__ = ["Comparison", "FileChange", "PartChange", "compare_wheels"]


@dataclass(frozen=True)
class PartChange:
    """How much more or less there is of one kind."""

    kind: Kind | Category
    size: int
    """What it takes in the old wheel, compressed, in bytes."""
    new_size: int

    @property
    def growth(self) -> int:
        """How many bytes were added, which is negative if it shrank."""
        return self.new_size - self.size


@dataclass(frozen=True)
class FileChange:
    """A file that takes more or less space than before."""

    path: str
    """Where it is in the new wheel, or in the old one if it is gone."""
    size: int | None
    """What it takes in the old wheel, or None if it is new."""
    new_size: int | None
    """What it takes in the new wheel, or None if it is gone."""

    @property
    def growth(self) -> int:
        """How many bytes were added, which is negative if it shrank."""
        return (self.new_size or 0) - (self.size or 0)


@dataclass(frozen=True)
class Comparison:
    """The difference in size between two wheels."""

    before: Path
    after: Path
    size: int
    """Size of the old wheel, in bytes."""
    new_size: int
    parts: tuple[PartChange, ...]
    """The kinds with another size, largest difference first."""
    files: tuple[FileChange, ...]
    """The files with another size, largest difference first."""

    @property
    def growth(self) -> int:
        """How many bytes were added, which is negative if the wheel shrank."""
        return self.new_size - self.size

    @property
    def growth_percent(self) -> float:
        """The growth as a percentage of the size of the old wheel."""
        return 100 * self.growth / self.size


def compare_wheels(
    before: str | os.PathLike[str],
    after: str | os.PathLike[str],
    settings: Settings | None = None,
) -> Comparison:
    """Find out what makes one wheel larger or smaller than another.

    This only looks at sizes. `verify_wheel` tells whether both do the same.

    Raises `InvalidWheelError` if one of the files is not a wheel, and `OSError` if
    it can't be opened.
    """
    old, old_files = _measure(before, settings or Settings())
    new, new_files = _measure(after, settings or Settings())
    old_parts = {part.kind: part.size for part in old.parts}
    new_parts = {part.kind: part.size for part in new.parts}
    parts = [
        PartChange(kind, old_parts.get(kind, 0), new_parts.get(kind, 0))
        for kind in old_parts.keys() | new_parts.keys()
    ]
    files = [
        FileChange(
            (new_files.get(key) or old_files[key])[0],
            old_files[key][1] if key in old_files else None,
            new_files[key][1] if key in new_files else None,
        )
        for key in old_files.keys() | new_files.keys()
    ]
    return Comparison(
        before=old.wheel,
        after=new.wheel,
        size=old.size,
        new_size=new.size,
        parts=tuple(
            sorted(
                (p for p in parts if p.growth), key=lambda p: (-abs(p.growth), p.kind)
            )
        ),
        files=tuple(
            sorted(
                (f for f in files if f.growth), key=lambda f: (-abs(f.growth), f.path)
            )
        ),
    )


def _measure(
    wheel: str | os.PathLike[str], settings: Settings
) -> tuple[Makeup, Mapping[str, tuple[str, int]]]:
    """Return what a wheel is made of, and the path and size of each file.

    The keys are the same in both wheels if it is the same file.
    """
    try:
        with open_wheel(wheel, settings) as contents:
            files = {
                _without_version(name): (name, entry_size(info))
                for name, info in contents.files.items()
            }
        return measure_wheel(wheel, settings), files
    except InvalidWheelError as error:
        # There are two wheels, so say which one it is.
        msg = f"{os.fspath(wheel)}: {error}"
        raise InvalidWheelError(msg) from error


def _without_version(path: str) -> str:
    """Leave the version out of the directories that have it in their name.

    Otherwise the metadata would look new in every release.

    >>> _without_version("demo-1.0.dist-info/METADATA")
    'demo.dist-info/METADATA'
    """
    return re.sub(r"^([^/]+)-[^-/]+\.(dist-info|data)/", r"\1.\2/", path)
