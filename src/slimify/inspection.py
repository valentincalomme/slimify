"""Inspect a built wheel for files that its users don't need."""

import configparser
import contextlib
import errno
import logging
import os
import re
import zipfile
import zlib
from collections.abc import Collection, Generator, Iterable, Iterator
from collections.abc import Set as AbstractSet
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath

from slimify._advice import BuildAdvice, advise
from slimify._code import choose_kinds
from slimify._progress import step
from slimify._references import References, defines_tests, find_references, parse
from slimify._rules import Category, categorize, find_skill, is_test_filename
from slimify._source import CannotSlimError, slim_source
from slimify._target import Target, find_target
from slimify.settings import (
    Settings,
    UnmatchedPattern,
    find_unmatched,
    matches,
)

__all__ = [
    "BuildAdvice",
    "Category",
    "FlaggedFile",
    "InvalidWheelError",
    "Report",
    "inspect_wheel",
]

_LOG = logging.getLogger(__name__)

# A zip file describes each file in front of its data, and again at the end. This is
# what that takes in bytes, besides the name.
LOCAL_HEADER_SIZE = 30
CENTRAL_HEADER_SIZE = 46

METADATA = r"[^/]+\.dist-info/METADATA"
WHEEL = r"[^/]+\.dist-info/WHEEL"


class InvalidWheelError(Exception):
    """The file can't be read as a wheel."""


@dataclass(frozen=True)
class FlaggedFile:
    """A file that looks unnecessary."""

    path: str
    category: Category
    size: int
    """Size once installed, in bytes."""
    savings: int
    """How much smaller the wheel gets without this file, in bytes."""


@dataclass(frozen=True)
class Report:
    """The result of inspecting a wheel."""

    wheel: Path
    size: int
    """Size of the wheel, in bytes."""
    flagged: tuple[FlaggedFile, ...]
    """Files that look unnecessary, largest savings first."""
    in_use: tuple[str, ...]
    """Files that look unnecessary by name, but that the package refers to."""
    unmatched: tuple[UnmatchedPattern, ...]
    """Patterns in the settings that match no file of the package."""
    advice: BuildAdvice | None
    """How to leave the flagged files out of the build, or None if there are none."""

    @property
    def savings(self) -> int:
        """How much smaller the wheel gets without the flagged files, in bytes."""
        return sum(file.savings for file in self.flagged)

    @property
    def savings_percent(self) -> float:
        """The savings as a percentage of the size of the wheel."""
        return 100 * self.savings / self.size


def inspect_wheel(
    wheel: str | os.PathLike[str], settings: Settings | None = None
) -> Report:
    """Find the files in a wheel that look unnecessary. The wheel is not changed.

    From the settings, this uses `keep`, `remove` and `code`: a file that only code
    that goes refers to is unnecessary too. The patterns of `overrides` are only
    compared with the files, for `unmatched`.

    Raises `InvalidWheelError` if the file is not a wheel, and `OSError` if it
    can't be opened.
    """
    with open_wheel(wheel, settings or Settings()) as contents:
        return contents.report()


@contextlib.contextmanager
def open_wheel(
    wheel: str | os.PathLike[str], settings: Settings
) -> Generator["WheelContents"]:
    """Open a wheel, and turn every way in which it can be broken into one error."""
    path = Path(wheel)
    _LOG.debug("opening %s", path)
    try:
        with zipfile.ZipFile(path) as archive:
            yield WheelContents(path, archive, settings)
    except OSError as error:
        # A damaged file can point to a place before its own start.
        if error.errno != errno.EINVAL:
            raise
        msg = f"not a readable wheel: {error}"
        raise InvalidWheelError(msg) from error
    except (
        zipfile.BadZipFile,
        zlib.error,
        EOFError,
        # Encrypted files, and unknown compression methods.
        RuntimeError,
        # The name of a file.
        UnicodeDecodeError,
    ) as error:
        msg = f"not a readable wheel: {error}"
        raise InvalidWheelError(msg) from error


def entry_size(info: zipfile.ZipInfo) -> int:
    """Return the bytes that a file takes in the archive, including its two headers.

    Files in a zip are compressed one by one, so removing one saves exactly this.
    """
    name = len(info.filename.encode())
    return (
        info.compress_size
        + LOCAL_HEADER_SIZE
        + CENTRAL_HEADER_SIZE
        + 2 * name
        + len(info.extra)
        + len(info.comment)
    )


class WheelContents:
    """The files of a wheel, and which of them are candidates for removal."""

    def __init__(
        self, wheel: Path, archive: zipfile.ZipFile, settings: Settings
    ) -> None:
        self.wheel = wheel
        self.archive = archive
        self._slimmed: dict[str, bytes] = {}
        self.files = {i.filename: i for i in archive.infolist() if not i.is_dir()}
        if not any(re.match(r"[^/]+\.dist-info/", name) for name in self.files):
            msg = "not a wheel: it has no .dist-info directory"
            raise InvalidWheelError(msg)
        if not all(PurePosixPath(name).parts for name in self.files):
            msg = "not a wheel: it has a file without a name"
            raise InvalidWheelError(msg)
        self.target = find_target(wheel.name, self._read_metadata(METADATA))
        self.settings = _fill_in(settings, self.target)

        # Where each file is installed, relative to site-packages.
        self.installed = dict(_installed_paths(self.files))
        self.python_files = [
            name for name, path in self.installed.items() if path.suffix == ".py"
        ]
        self.stubs = [
            name for name, path in self.installed.items() if path.suffix == ".pyi"
        ]
        # Two files can have the same name as a module, such as `a.py` and
        # `a/__init__.py`, so not every Python file is in here.
        self.modules = {
            _module_name(self.installed[name]): name for name in self.python_files
        }
        # What the user asks for wins over the rules, and keep wins over remove.
        self.kept = {
            name
            for name, path in self.installed.items()
            if matches(path, settings.keep)
        }
        self.chosen = {
            name
            for name, path in self.installed.items()
            if name not in self.kept and matches(path, settings.remove)
        }
        self.unmatched = find_unmatched(settings, self.installed.values())
        self.candidates = dict(self._find_candidates())

    def report(self) -> Report:
        """List the files that look unnecessary."""
        step("Looking for unnecessary files")
        in_use = self.find_in_use()
        flagged = [
            FlaggedFile(
                path=info.filename,
                category=self.candidates[info.filename],
                size=info.file_size,
                savings=entry_size(info),
            )
            for info in self.files.values()
            if info.filename in self.candidates and info.filename not in in_use
        ]
        return Report(
            wheel=self.wheel,
            size=self.wheel.stat().st_size,
            flagged=tuple(sorted(flagged, key=lambda file: (-file.savings, file.path))),
            in_use=tuple(sorted(in_use)),
            unmatched=self.unmatched,
            advice=self._advise([file.path for file in flagged]),
        )

    def _advise(self, flagged: Collection[str]) -> BuildAdvice | None:
        if not flagged:
            return None
        return advise(
            self._read_metadata(WHEEL),
            # Not where they are installed, because a backend that uses a .data
            # directory has other settings for those files.
            {PurePosixPath(name): self.candidates[name] for name in flagged},
            [PurePosixPath(name) for name in self.files.keys() - set(flagged)],
        )

    def _read_metadata(self, pattern: str) -> str:
        """Return the text of a metadata file, or nothing if there isn't exactly one."""
        found = [name for name in self.files if re.fullmatch(pattern, name)]
        text = self.archive.read(found[0]) if len(found) == 1 else b""
        return text.decode(errors="replace")

    def _find_candidates(self) -> Iterator[tuple[str, Category]]:
        siblings = frozenset(str(path) for path in self.installed.values())
        for name, path in self.installed.items():
            if name in self.kept:
                continue
            if name in self.chosen:
                yield name, Category.CHOSEN
                continue
            category = categorize(path, siblings)
            if (
                category is None
                and is_test_filename(path)
                and find_skill(path, siblings) is None
            ):
                tree = parse(self.archive.read(name))
                if tree is not None and defines_tests(tree):
                    category = Category.TESTS
            if category is not None:
                yield name, category

    def find_in_use(self) -> set[str]:
        """Return the candidates that the rest of the package refers to.

        Starts from every module that is not a candidate, and follows imports from
        there. A candidate that is reached is needed, and so is what it refers to.
        """
        if not self.candidates:
            return set()

        # In doubt a file is in use, see
        # https://valentincalomme.github.io/slimify/contributing/decisions/#follow-the-imports-dont-trust-names
        reached: set[str] = set()
        path_parts: set[str] = set()
        queue = [name for name in self.python_files if name not in self.candidates]
        queue += self._resolve(_module_name(self.installed[name]) for name in queue)
        queue += self._resolve(self._entry_points())
        while queue:
            while queue:
                name = queue.pop()
                if name in reached or name in self.chosen:
                    continue
                reached.add(name)
                if name.endswith(".py"):
                    references = self._references(name)
                    path_parts |= references.path_parts
                    imported = self._resolve(references.modules)
                    for other in self.candidates.keys() & set(imported) - reached:
                        _LOG.debug("%s stays, because %s imports it", other, name)
                    queue += imported
            packages = {
                self.installed[name].parent
                for name in reached & self.candidates.keys()
                if name.endswith("/__init__.py")
            }
            # Packages that compile code for their users, such as Cython.
            compilers = {
                self.installed[name].parts[0]
                for name in reached
                if self.candidates.get(name) is Category.SOURCES
            }
            queue = [
                name
                for name, category in self.candidates.items()
                if name not in reached
                and (
                    self._is_likely_in_use(name, packages, path_parts)
                    or (
                        category is Category.SOURCES
                        and self.installed[name].parts[0] in compilers
                    )
                )
            ]
            for name in queue:
                _LOG.debug("%s stays, because the package seems to open it", name)
        return (reached & self.candidates.keys()) - self.chosen

    def _references(self, name: str) -> References:
        source, path = self.archive.read(name), self.installed[name]
        settings = self.settings.for_file(path)
        if settings.code and name not in self.kept:
            # What goes doesn't count. Otherwise a second run would remove more files.
            with contextlib.suppress(CannotSlimError):
                source = self.slim(name)
        tree = parse(source)
        # Code for another Python version, or a template. No tool can follow its
        # imports.
        if tree is None:
            _LOG.debug("%s can't be parsed, so what it uses is not known", name)
            return References()
        return find_references(tree, ".".join(path.parts[:-1]))

    def slim(self, name: str) -> bytes:
        """Return a module without what the settings remove, or raise `CannotSlimError`.

        The result is kept, because slimming needs it for the references of a module
        and once more for the new wheel.
        """
        if name not in self._slimmed:
            path = self.installed[name]
            self._slimmed[name] = slim_source(
                self.archive.read(name),
                self.settings.for_file(path),
                path,
                target=self.target,
            )
        return self._slimmed[name]

    def _resolve(self, dotted_names: Iterable[str]) -> list[str]:
        """Return the files that run when these names are imported, parents included."""
        found = []
        for dotted_name in dotted_names:
            parts = dotted_name.split(".")
            prefixes = (".".join(parts[:end]) for end in range(1, len(parts) + 1))
            found += [self.modules[p] for p in prefixes if p in self.modules]
        return found

    def _is_likely_in_use(
        self,
        name: str,
        packages: AbstractSet[PurePosixPath],
        path_parts: AbstractSet[str],
    ) -> bool:
        """Tell whether a candidate may be needed although no import leads to it.

        `packages` are the directories of candidates that are in use, and `path_parts`
        the words that code in use has in its strings.
        """
        category = self.candidates[name]
        path = self.installed[name]
        if category in {Category.BYTECODE, Category.CHOSEN}:
            return False
        if category in {Category.TESTS, Category.DOCS} and not packages.isdisjoint(
            path.parents
        ):
            # Test modules are run one by one, so one that is in use says nothing
            # about the next. Its data can't be told apart, so all of it is kept.
            return category is Category.DOCS or path.suffix != ".py"
        if category is Category.TESTS:
            # "test" is too common a word to look for in strings.
            return False
        return not path_parts.isdisjoint(_telling_parts(path, category))

    def _entry_points(self) -> list[str]:
        """Return the modules that the wheel's commands and plugins load."""
        found = []
        for name in self.files:
            if re.fullmatch(r"[^/]+\.dist-info/entry_points\.txt", name):
                parser = configparser.ConfigParser(
                    delimiters=("=",), interpolation=None, strict=False
                )
                try:
                    parser.read_string(self.archive.read(name).decode(errors="replace"))
                except configparser.Error:
                    continue
                found += [
                    re.split(r"[:\[]", value)[0].strip()
                    for section in parser.sections()
                    for value in parser[section].values()
                ]
        return found


def _fill_in(settings: Settings, target: Target) -> Settings:
    """Return the settings with the code that goes from this wheel without asking."""
    return replace(
        settings,
        code=choose_kinds(settings.code, target),
        overrides=tuple(
            part
            if part.code is None
            else replace(part, code=choose_kinds(part.code, target))
            for part in settings.overrides
        ),
    )


def _telling_parts(path: PurePosixPath, category: Category) -> set[str]:
    """Return the parts of a path that code has to mention to open the file."""
    if category is Category.DOCS:
        return set(path.parts[1:])
    return {path.name}


def _installed_paths(names: Iterable[str]) -> Iterator[tuple[str, PurePosixPath]]:
    """Map files to their place in site-packages, leaving out all other files.

    Metadata is needed by installers. Scripts, headers and data files are put
    elsewhere by an explicit choice of the author, so they are left alone too.
    """
    for name in names:
        path = PurePosixPath(name)
        top = path.parts[0]
        if top.endswith(".dist-info"):
            continue
        if top.endswith(".data"):
            if (rest := path.parts[2:]) and path.parts[1] in {"purelib", "platlib"}:
                yield name, PurePosixPath(*rest)
            continue
        yield name, path


def _module_name(path: PurePosixPath) -> str:
    parts = path.with_suffix("").parts
    return ".".join(parts[:-1] if parts[-1] == "__init__" and len(parts) > 1 else parts)
