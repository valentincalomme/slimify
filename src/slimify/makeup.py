"""Measure what a wheel is made of."""

import enum
import hashlib
import os
import sys
import zlib
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from slimify._code import AUTOMATIC, choose_kinds
from slimify._compiled import find_symbols
from slimify._progress import track
from slimify._source import CannotSlimError, slim_source, split_source
from slimify._target import Target, narrow
from slimify.inspection import Category, WheelContents, entry_size, open_wheel
from slimify.settings import Settings

__all__ = [
    "Copies",
    "FileWithSymbols",
    "Kind",
    "LargeFile",
    "Makeup",
    "NarrowerWheel",
    "Part",
    "measure_wheel",
]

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
class FileWithSymbols:
    """A compiled file that holds symbols, which only debuggers and profilers use."""

    path: str
    size: int
    """What the symbols take in the wheel, compressed, in bytes. This is an estimate."""
    installed_size: int
    """What the symbols take once installed, in bytes."""


@dataclass(frozen=True)
class Copies:
    """Files with exactly the same content."""

    paths: tuple[str, ...]
    size: int
    """What all of them but one take in the wheel, compressed, in bytes."""
    installed_size: int
    """What all of them but one take once installed, in bytes."""


@dataclass(frozen=True)
class NarrowerWheel:
    """A wheel that is only for one version of Python, or for one system."""

    target: str
    """What it is for: a system such as `Windows`, or the version of Python here."""
    savings: int
    """How much smaller it can be than this one, in bytes. This is an estimate."""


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
    symbols: tuple[FileWithSymbols, ...]
    """Compiled files for Linux with symbols, largest symbols first."""
    copies: tuple[Copies, ...]
    """Compiled and other files that are in the wheel more than once, largest first."""
    narrower: tuple[NarrowerWheel, ...]
    """Wheels that could do without some of the code, largest savings first."""


def measure_wheel(
    wheel: str | os.PathLike[str], settings: Settings | None = None
) -> Makeup:
    """Measure what a wheel is made of.

    Unnecessary files are counted by their category, and all other files by what is
    in them. Modules are divided into code, comments and docstrings. Symbols and copies
    are a part of these sizes too, so they don't add to them.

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
    symbols: list[FileWithSymbols] = []
    # Python modules and metadata are left out: many are the same by coincidence, such
    # as an empty __init__.py, and each has to be where it is.
    comparable: list[str] = []
    narrower: Counter[str] = Counter()

    for name, info in track(
        contents.files.items(), "Measuring files", lambda file: file[1].file_size
    ):
        kind = flagged.get(name) or _kind(name, contents.installed.get(name))
        size, installed_size = entry_size(info), info.file_size
        if kind is Kind.CODE and name not in contents.kept:
            narrower.update(_measure_narrower(contents, name))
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
        if kind is Kind.COMPILED and (
            found := find_symbols(contents.archive.read(name))
        ):
            # Compressing only the symbols takes far less time than compressing the file
            # with and without them. For 25 wheels, the result differed at most 0.2% of
            # the wheel from what `strip` saved.
            taken = min(_compressed_size(found), info.compress_size)
            symbols.append(FileWithSymbols(name, taken, len(found)))
        if kind in {Kind.COMPILED, Kind.DATA} and info.file_size:
            comparable.append(name)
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
        symbols=tuple(sorted(symbols, key=lambda file: (-file.size, file.path))),
        copies=tuple(
            sorted(_find_copies(contents, comparable), key=lambda c: (-c.size, c.paths))
        ),
        narrower=tuple(
            NarrowerWheel(target, saved)
            for target, saved in sorted(narrower.items(), key=lambda n: (-n[1], n[0]))
            if saved > 0
        ),
    )


def _measure_narrower(contents: WheelContents, name: str) -> Mapping[str, int]:
    """Return how much smaller a module gets in a wheel for one version or system."""
    targets = dict(narrow(contents.target, sys.version_info[:2]))
    if not targets:
        return {}
    source, path = contents.archive.read(name), contents.installed[name]
    code = contents.settings.for_file(path).code

    def slim(target: Target) -> bytes:
        kinds = [kind for kind in choose_kinds(code, target) if kind in AUTOMATIC]
        return slim_source(source, Settings(code=tuple(kinds)), path, target=target)

    try:
        # What this wheel can do without already is not a reason to divide it.
        now = slim(contents.target)
        smaller = {name: slim(target) for name, target in targets.items()}
    except CannotSlimError:
        return {}
    size = _compressed_size(now)
    return {
        target: size - _compressed_size(new)
        for target, new in smaller.items()
        if new != now
    }


def _find_copies(contents: WheelContents, names: Iterable[str]) -> Iterator[Copies]:
    # The zip file has a checksum of each file, so most don't have to be read. It is a
    # short one, so files with the same checksum can still differ.
    alike: defaultdict[tuple[int, int], list[str]] = defaultdict(list)
    for name in names:
        info = contents.files[name]
        alike[info.CRC, info.file_size].append(name)
    for group in alike.values():
        if len(group) == 1:
            continue
        same: defaultdict[bytes, list[str]] = defaultdict(list)
        for name in group:
            digest = hashlib.sha256(contents.archive.read(name)).digest()
            same[digest].append(name)
        for paths in same.values():
            if len(paths) > 1:
                _, *extra = [contents.files[path] for path in sorted(paths)]
                yield Copies(
                    paths=tuple(sorted(paths)),
                    size=sum(entry_size(info) for info in extra),
                    installed_size=sum(info.file_size for info in extra),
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
