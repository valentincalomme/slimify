"""Write a smaller copy of a wheel."""

import ast
import base64
import csv
import hashlib
import io
import logging
import os
import re
import shutil
import tempfile
import zipfile
from collections.abc import Collection, Container, Iterable, Mapping
from contextlib import closing
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath

from slimify._compression import compress, write_compressed
from slimify._progress import track
from slimify._references import parse
from slimify._source import CannotSlimError, slim_source
from slimify._target import Target
from slimify.inspection import (
    FlaggedFile,
    InvalidWheelError,
    WheelContents,
    open_wheel,
)
from slimify.settings import Settings, UnmatchedPattern

__all__ = ["ChangedFile", "Item", "SkippedFile", "SlimReport", "slim_wheel"]


_LOG = logging.getLogger(__name__)


@dataclass(frozen=True)
class Item:
    """One thing to remove: a file, or a docstring, the comments or code of a module."""

    path: str
    line: int | None = None
    """Where a docstring starts, or `COMMENTS` or `CODE`. None is the whole file."""
    name: str = ""
    """What a docstring belongs to, such as `Greeter.greet`."""


# Not the number of any line, since those start at 1
COMMENTS = 0
CODE = -1  # What the setting `code` removes from a module


@dataclass(frozen=True)
class ChangedFile:
    """A module or type stub that comments, docstrings or code were removed from."""

    path: str
    size: int
    """Size before, in bytes."""
    new_size: int
    """Size after, in bytes."""


@dataclass(frozen=True)
class SkippedFile:
    """A module or type stub that stays as it was, because changing it was not safe."""

    path: str
    reason: str


@dataclass(frozen=True)
class SlimReport:
    """The result of slimming a wheel."""

    wheel: Path
    output: Path | None
    """The new wheel, or None if nothing was written."""
    size: int
    new_size: int
    removed: tuple[FlaggedFile, ...]
    """Files that are not in the new wheel, largest savings first."""
    changed: tuple[ChangedFile, ...]
    skipped: tuple[SkippedFile, ...]
    reads_docstrings: tuple[str, ...]
    """Modules that read docstrings while running, if docstrings were changed."""
    unmatched: tuple[UnmatchedPattern, ...]
    """Patterns in the settings that match no file of the package."""
    automatic: tuple[str, ...]
    """Kinds of code that go without a setting, because of the name of the wheel."""

    @property
    def savings(self) -> int:
        """How much smaller the wheel is, in bytes."""
        return self.size - self.new_size

    @property
    def savings_percent(self) -> float:
        """How much smaller the wheel is, as a percentage of its size."""
        return 100 * self.savings / self.size


def slim_wheel(
    wheel: str | os.PathLike[str],
    output_directory: str | os.PathLike[str] | None = None,
    settings: Settings | None = None,
    needed: Collection[Item] = (),
) -> SlimReport:
    """Write a smaller copy of a wheel, under the same name, to a directory.

    Without `output_directory` nothing is kept, but the report is the same. To
    replace a wheel, pass the directory that it is in.

    What is in `needed` stays, see `diagnose_wheel`.

    Slimming is deterministic and idempotent. The same wheel and settings give the
    same files on every system, and slimming the result again changes nothing. A wheel
    with nothing to remove is copied as it is.

    Raises `InvalidWheelError` if the file is not a wheel that can be rewritten, and
    `OSError` if a file can't be read or written.
    """
    settings = settings or Settings()
    wheel = Path(wheel)
    directory = None if output_directory is None else Path(output_directory)
    if directory is not None:
        directory.mkdir(parents=True, exist_ok=True)

    # The new wheel appears in one step, so a failure never leaves half a file. That
    # only works within one disk, so the temporary directory is in the one for the
    # output.
    with tempfile.TemporaryDirectory(prefix=".slimify-", dir=directory) as temporary:
        new = Path(temporary, wheel.name)
        with open_wheel(wheel, settings) as contents:
            size = wheel.stat().st_size
            record = _find_record(contents)
            files = {item.path for item in needed if item.line is None}
            flagged = contents.report().flagged
            removed = tuple(file for file in flagged if file.path not in files)
            edits = _edit_modules(contents, {f.path for f in flagged}, needed)
            # The new size has no say in this. It depends on the zlib of this system,
            # and what is in the new wheel can't depend on that.
            if removed or edits.contents:
                _write(new, contents, record, {f.path for f in removed}, edits.contents)
            else:
                _LOG.debug("nothing to remove, so this is a copy of the original")
                shutil.copyfile(wheel, new)
        new_size = new.stat().st_size
        output = None
        if directory is not None:
            output = directory / wheel.name
            new.replace(output)
            _LOG.debug("wrote %s, %d bytes instead of %d", output, new_size, size)

    return SlimReport(
        wheel=wheel,
        output=output,
        size=size,
        new_size=new_size,
        removed=removed,
        changed=tuple(edits.changed),
        skipped=tuple(edits.skipped),
        reads_docstrings=tuple(edits.reads_docstrings),
        unmatched=contents.unmatched,
        automatic=tuple(
            kind for kind in contents.settings.code if kind not in settings.code
        ),
    )


class _Edits:
    def __init__(self) -> None:
        self.contents: dict[str, bytes] = {}
        self.changed: list[ChangedFile] = []
        self.skipped: list[SkippedFile] = []
        self.reads_docstrings: list[str] = []


def _edit_modules(
    contents: WheelContents,
    removed: Container[str],
    needed: Iterable[Item],
) -> _Edits:
    edits = _Edits()
    settings = contents.settings
    needed_lines: dict[str, set[int]] = {}
    for item in needed:
        if item.line is not None:
            needed_lines.setdefault(item.path, set()).add(item.line)
    if not settings.changes_code:
        return edits
    for name in track(
        [*contents.python_files, *contents.stubs],
        "Shortening modules",
        lambda name: contents.files[name].file_size,
    ):
        if name in removed or name in contents.kept:
            continue
        source = contents.archive.read(name)
        # Also in files whose own docstrings stay: they can read those of others.
        if settings.changes_docstrings and _reads_docstrings(source):
            edits.reads_docstrings.append(name)
        path, lines = contents.installed[name], needed_lines.get(name, set())
        file_settings = settings.for_file(path)
        if not file_settings.changes_code:
            continue
        try:
            new = (
                slim_module(source, file_settings, path, lines, contents.target)
                if lines
                else contents.slim(name)
            )
        except CannotSlimError as error:
            _LOG.debug("%s stays as it is: %s", name, error)
            edits.skipped.append(SkippedFile(name, str(error)))
            continue
        if new != source:
            edits.contents[name] = new
            edits.changed.append(ChangedFile(name, len(source), len(new)))
    return edits


def slim_module(
    source: bytes,
    settings: Settings,
    path: PurePosixPath,
    needed: Container[int],
    target: Target,
) -> bytes:
    """Do the same as `slim_source`, but `needed` can hold `COMMENTS` and `CODE` too."""
    if COMMENTS in needed:
        settings = replace(settings, comments=())
    if CODE in needed:
        settings = replace(settings, code=())
    return slim_source(source, settings, path, needed, target)


def _reads_docstrings(source: bytes) -> bool:
    """Tell whether a module uses the docstrings of other objects."""
    tree = parse(source)
    return tree is not None and any(
        isinstance(node, ast.Attribute) and node.attr in {"__doc__", "getdoc"}
        for node in ast.walk(tree)
    )


def _find_record(contents: WheelContents) -> str:
    """Return the path of the list of files and hashes that every wheel has."""
    found = [n for n in contents.files if re.fullmatch(r"[^/]+\.dist-info/RECORD", n)]
    if len(found) != 1:
        msg = "not a wheel: it needs one RECORD file"
        raise InvalidWheelError(msg)
    if not contents.files.keys().isdisjoint({f"{found[0]}.jws", f"{found[0]}.p7s"}):
        msg = "the wheel is signed, and changing it would break the signature"
        raise InvalidWheelError(msg)
    return found[0]


def _write(
    path: Path,
    contents: WheelContents,
    record: str,
    removed: Container[str],
    changed: Mapping[str, bytes],
) -> None:
    def read(name: str) -> bytes:
        if name == record:
            return _update_record(contents.archive.read(name), removed, changed)
        return changed[name] if name in changed else contents.archive.read(name)

    names = [name for name in contents.files if name not in removed]
    with (
        path.open("wb") as file,
        zipfile.ZipFile(file, "w") as archive,
        closing(compress(map(read, names))) as compressed,
    ):
        for name, content in zip(
            track(names, "Writing files", lambda name: contents.files[name].file_size),
            compressed,
            strict=True,
        ):
            info = contents.files[name]
            # The same input has to give the same output, so nothing here is random.
            entry = zipfile.ZipInfo(name, info.date_time)
            # Some zip files don't have permissions. This is what `ZipFile` makes of it.
            entry.external_attr = info.external_attr or 0o600 << 16
            entry.create_system = info.create_system
            write_compressed(file, archive, entry, content)


def _update_record(
    record: bytes, removed: Container[str], changed: Mapping[str, bytes]
) -> bytes:
    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\n")
    for row in csv.reader(io.StringIO(record.decode(), newline="")):
        if not row or row[0] in removed:
            continue
        if (data := changed.get(row[0])) is not None:
            digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest())
            checksum = f"sha256={digest.decode().rstrip('=')}"
            writer.writerow([row[0], checksum, str(len(data))])
        else:
            writer.writerow(row)
    return output.getvalue().encode()
