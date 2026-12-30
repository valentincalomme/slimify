"""Measure what a wheel is made of."""

import enum
import os
import zlib
from collections import Counter
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from slimify._progress import track
from slimify._source import split_source
from slimify.inspection import Category, WheelContents, entry_size, open_wheel
from slimify.settings import Settings

__all__ = ["Kind", "LargeFile", "Makeup", "Part", "measure_wheel"]

COMPILED_SUFFIXES = frozenset({".a", ".dll", ".dylib", ".exe", ".lib", ".pyd", ".so"})
LARGEST = 5


class Kind(enum.StrEnum):
    """What the needed part of a wheel is made of."""

    CODE = "code"
    COMMENTS = "comments"
    DOCSTRINGS = "docstrings"
    STUBS = "stubs"
    COMPILED = "compiled"
    DATA = "data"
    METADATA = "metadata"


@dataclass(frozen=True)
class Part:
    """Everything of one kind in a wheel."""

    kind: Kind | Category
    size: int
    """What it takes in the wheel, compressed, in bytes."""
    installed_size: int
    """What it takes once installed, in bytes."""
    files: int
    """How many files hold it."""


@dataclass(frozen=True)
class LargeFile:
    """One of the largest files in a wheel."""

    path: str
    size: int
    installed_size: int


@dataclass(frozen=True)
class Makeup:
    """What a wheel is made of."""

    wheel: Path
    size: int
    """Size of the wheel, in bytes. The sizes of the parts add up to this."""
    installed_size: int
    parts: tuple[Part, ...]
    """Largest first."""
    largest: tuple[LargeFile, ...]


def measure_wheel(
    wheel: str | os.PathLike[str], settings: Settings | None = None
) -> Makeup:
    """Measure what a wheel is made of.

    Unnecessary files are counted by their category, and all other files by what is
    in them. Modules are divided into code, comments and docstrings.

    Raises `InvalidWheelError` if the file is not a wheel, and `OSError` if it
    can't be opened.
    """
    with open_wheel(wheel, settings or Settings()) as contents:
        return _measure(contents)


def _measure(contents: WheelContents) -> Makeup:
    flagged = {file.path: file.category for file in contents.report().flagged}
    sizes: Counter[Kind | Category] = Counter()
    installed: Counter[Kind | Category] = Counter()
    files: Counter[Kind | Category] = Counter()

    for name, info in track(
        contents.files.items(), "Measuring files", lambda file: file[1].file_size
    ):
        kind = flagged.get(name) or _kind(name, contents.installed.get(name))
        size, installed_size = entry_size(info), info.file_size
        if kind is Kind.CODE and (split := split_source(contents.archive.read(name))):
            for part, before, after in zip(
                (Kind.COMMENTS, Kind.DOCSTRINGS), split, split[1:], strict=False
            ):
                if before == after:
                    continue
                # Files are compressed as a whole, so what a part takes is an estimate:
                # how much smaller the file gets without it.
                saved = max(0, _compressed_size(before) - _compressed_size(after))
                sizes[part] += saved
                installed[part] += len(before) - len(after)
                files[part] += 1
                size -= saved
                installed_size -= len(before) - len(after)
        sizes[kind] += size
        installed[kind] += installed_size
        files[kind] += 1

    total = contents.wheel.stat().st_size
    # What is left is the end of the zip file, which is not part of any file.
    sizes[Kind.METADATA] += total - sizes.total()
    largest = sorted(
        contents.files.values(), key=lambda i: (-entry_size(i), i.filename)
    )
    return Makeup(
        wheel=contents.wheel,
        size=total,
        installed_size=installed.total(),
        parts=tuple(
            Part(kind, size, installed[kind], files[kind])
            for kind, size in sorted(
                sizes.items(), key=lambda item: (-item[1], item[0])
            )
        ),
        largest=tuple(
            LargeFile(info.filename, entry_size(info), info.file_size)
            for info in largest[:LARGEST]
        ),
    )


def _kind(name: str, path: PurePosixPath | None) -> Kind:
    if PurePosixPath(name).parts[0].endswith(".dist-info"):
        return Kind.METADATA
    suffixes = PurePosixPath(name).suffixes
    if path is not None and path.suffix == ".py":
        return Kind.CODE
    if path is not None and path.suffix == ".pyi":
        return Kind.STUBS
    # Libraries on Linux can have a version behind the suffix, as in libx.so.3.
    if not COMPILED_SUFFIXES.isdisjoint(suffixes[-1:]) or ".so" in suffixes:
        return Kind.COMPILED
    return Kind.DATA


def _compressed_size(data: bytes) -> int:
    """Return the size as in a zip file, which has no header or checksum of its own."""
    compressor = zlib.compressobj(wbits=-zlib.MAX_WBITS)
    return len(compressor.compress(data) + compressor.flush())
