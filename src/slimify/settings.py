"""Settings, and where they come from: options, the environment or a file."""

import enum
import os
import re
import tomllib
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, replace
from fnmatch import fnmatchcase
from pathlib import Path, PurePosixPath
from typing import Any

__all__ = [
    "Comments",
    "Docstrings",
    "Override",
    "Settings",
    "SettingsError",
    "load_settings",
]

CONFIG_FILES = ("slimify.toml", ".slimify.toml", "pyproject.toml")
NONE = "none"
UNITS = {"b": 1, "kb": 1000, "mb": 1000**2, "gb": 1000**3}


class SettingsError(Exception):
    """A setting has a value that slimify doesn't understand."""


class Comments(enum.StrEnum):
    """Kinds of comments to remove. Licence notices always stay."""

    ALL = "all"
    DIRECTIVES = "directives"
    """Comments for tools, such as `noqa` and `type: ignore`."""
    TODOS = "todos"
    """Comments that start with `TODO`, `FIXME`, `XXX` or `HACK`."""


class Docstrings(enum.StrEnum):
    """Parts of docstrings to remove."""

    ALL = "all"
    DETAILS = "details"
    """Everything after the first paragraph."""
    SECTIONS = "sections"
    """Sections such as `Args` and `Returns`."""
    DOCTESTS = "doctests"
    """Examples that start with `>>>`, with their output."""


KINDS = ("modules", "classes", "functions", "methods")
SCOPES = (
    *KINDS,
    "public",
    "private",
    "magic",
    *(f"{access}-{kind}" for access in ("public", "private") for kind in KINDS),
    "init-modules",
    "magic-methods",
)
"""Whose docstrings to change, for example with `private:all`."""


@dataclass(frozen=True)
class Override:
    """Other settings for the code of some files. None leaves a setting as it is."""

    files: tuple[str, ...]
    """Patterns of files, like those of `Settings.keep`."""
    comments: tuple[str, ...] | None = None
    docstrings: tuple[str, ...] | None = None
    forbid_comments: tuple[str, ...] | None = None

    def __post_init__(self) -> None:
        """Refuse the same mistakes as in the settings for all files."""
        comments = (*(self.comments or ()), *(self.forbid_comments or ()))
        _check_kinds(comments, self.docstrings or ())


@dataclass(frozen=True)
class Settings:
    """What to remove from a wheel. The defaults only remove unnecessary files."""

    comments: tuple[str, ...] = ()
    """Kinds from `Comments`, or patterns such as `# region*`."""
    docstrings: tuple[str, ...] = ()
    """Parts from `Docstrings`, for all docstrings or for a scope: `private:all`."""
    keep: tuple[str, ...] = ()
    """Patterns of files to leave alone, such as `demo/tests/public/*`."""
    remove: tuple[str, ...] = ()
    """Patterns of extra files to remove."""
    max_size: int | None = None
    """The largest size that `slimify check` accepts, in bytes."""
    max_total_size: int | None = None
    """The same for the wheel and its dependencies together."""
    include_dependencies: tuple[str, ...] = ()
    """If given, only these count for the total, with everything that they need."""
    exclude_dependencies: tuple[str, ...] = ()
    """These don't count for the total, and neither does what only they need."""
    forbid_comments: tuple[str, ...] = ()
    """Comments that `slimify check` doesn't accept, written like `comments`."""
    overrides: tuple[Override, ...] = ()
    """Exceptions for some files. If several set the same thing, the last one wins."""

    def __post_init__(self) -> None:
        """Refuse kinds that don't exist, since they would do nothing."""
        _check_kinds((*self.comments, *self.forbid_comments), self.docstrings)

    def for_file(self, path: PurePosixPath) -> "Settings":
        """Return the settings for one file, with the overrides for it filled in.

        >>> override = Override(files=("demo/api.py",), comments=())
        >>> settings = Settings(comments=("all",), overrides=(override,))
        >>> settings.for_file(PurePosixPath("demo/api.py")).comments
        ()
        >>> settings.for_file(PurePosixPath("demo/core.py")).comments
        ('all',)
        """
        values: dict[str, Any] = {}
        for override in self.overrides:
            if matches(path, override.files):
                given = {name: getattr(override, name) for name in OVERRIDABLE.values()}
                values |= {k: v for k, v in given.items() if v is not None}
        return replace(self, overrides=(), **values)

    def docstring_parts(self, scopes: Collection[str]) -> set[str]:
        """Return what has to go from a docstring that is in all of these scopes.

        >>> settings = Settings(docstrings=("sections", "private:doctests"))
        >>> sorted(settings.docstring_parts({"methods", "private"}))
        ['doctests', 'sections']
        """
        divided = [value.rpartition(":") for value in self.docstrings]
        return {part for scope, _, part in divided if not scope or scope in scopes}

    @property
    def changes_code(self) -> bool:
        """Whether modules can change, and not only the list of files."""
        return self.changes_docstrings or any(
            part.comments for part in (self, *self.overrides)
        )

    @property
    def changes_docstrings(self) -> bool:
        """Whether docstrings can change in any module."""
        return any(part.docstrings for part in (self, *self.overrides))

    @property
    def forbids_comments(self) -> bool:
        """Whether `slimify check` has to look for comments in any module."""
        return any(part.forbid_comments for part in (self, *self.overrides))


KEYS = {
    "comments": "comments",
    "docstrings": "docstrings",
    "keep": "keep",
    "remove": "remove",
    "max-size": "max_size",
    "max-total-size": "max_total_size",
    "include-dependencies": "include_dependencies",
    "exclude-dependencies": "exclude_dependencies",
    "forbid-comments": "forbid_comments",
}
SIZES = frozenset({"max-size", "max-total-size"})
PATTERNS = frozenset({"keep", "remove"})
NAMES = frozenset({"include-dependencies", "exclude-dependencies"})
# Not in KEYS, because only a file can hold it. An option or a variable has one value,
# and an override needs several that belong together.
OVERRIDES = "overrides"
OVERRIDABLE = {key: KEYS[key] for key in ("comments", "docstrings", "forbid-comments")}


def load_settings(
    options: Mapping[str, object] | None = None,
    *,
    config: str | os.PathLike[str] | None = None,
    directory: str | os.PathLike[str] = ".",
    environ: Mapping[str, str] | None = None,
) -> Settings:
    """Combine settings. Options win over the environment, which wins over the file.

    `options` uses the same keys as the file, such as `max-size`. Without `config`,
    the first file in `directory` that has settings for slimify is used.

    Raises `SettingsError` for a value or key that is not understood, and `OSError`
    if `config` can't be opened.
    """
    environ = os.environ if environ is None else environ
    values: dict[str, Any] = {}

    path = Path(config) if config is not None else _find_config(Path(directory))
    if path is not None:
        content = dict(_read_config(path) or {})
        if OVERRIDES in content:
            origin = f"{path.name}: {OVERRIDES}"
            values[OVERRIDES] = _convert_overrides(content.pop(OVERRIDES), origin)
        for key, value in content.items():
            if key not in KEYS:
                choices = _choices([*KEYS, OVERRIDES])
                msg = f"{path.name}: unknown setting {key!r}, use {choices}"
                raise SettingsError(msg)
            values[KEYS[key]] = _convert(key, value, f"{path.name}: {key}")

    for key, name in KEYS.items():
        variable = f"SLIMIFY_{name.upper()}"
        if text := environ.get(variable):
            values[name] = _convert(key, _split(key, text), variable)

    for key, value in (options or {}).items():
        values[KEYS[key]] = _convert(key, value, f"--{key}")
    return Settings(**values)


def parse_size(text: str) -> int:
    """Return a number of bytes, from a size in the decimal units that PyPI uses.

    >>> parse_size("500 kB"), parse_size("1.5MB"), parse_size("2000")
    (500000, 1500000, 2000)
    """
    found = re.fullmatch(r"(\d+(?:\.\d+)?)\s*([kmg]?b)?", text.strip().lower())
    if found is None:
        msg = f"{text!r} is not a size, use for example 500kB or 2MB"
        raise ValueError(msg)
    return int(float(found[1]) * UNITS[found[2] or "b"])


def matches(path: PurePosixPath, patterns: Iterable[str]) -> bool:
    """Tell whether a pattern matches a file, or a directory that it is in.

    >>> matches(PurePosixPath("demo/tests/data/a.csv"), ["demo/tests"])
    True
    """
    names = [str(part) for part in (path, *path.parents[:-1])]
    return any(
        fnmatchcase(name, pattern.rstrip("/")) for pattern in patterns for name in names
    )


def _find_config(directory: Path) -> Path | None:
    for name in CONFIG_FILES:
        path = directory / name
        if path.is_file() and _read_config(path) is not None:
            return path
    return None


def _read_config(path: Path) -> dict[str, object] | None:
    """Return the settings in a file, or None for a `pyproject.toml` without any."""
    try:
        content = tomllib.loads(path.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as error:
        msg = f"{path.name}: {error}"
        raise SettingsError(msg) from error
    if path.name != "pyproject.toml":
        return content
    table = content.get("tool", {}).get("slimify")
    if table is not None and not isinstance(table, dict):
        msg = f"{path.name}: tool.slimify is not a table"
        raise SettingsError(msg)
    return table


def _convert_overrides(value: object, origin: str) -> tuple[Override, ...]:
    if not isinstance(value, list) or not all(isinstance(v, dict) for v in value):
        msg = f"{origin}: expected a list of tables, not {value!r}"
        raise SettingsError(msg)
    return tuple(
        _convert_override(table, f"{origin}: number {number}")
        for number, table in enumerate(value, 1)
    )


def _convert_override(table: Mapping[str, object], origin: str) -> Override:
    if unknown := [key for key in table if key not in {"files", *OVERRIDABLE}]:
        choices = _choices(["files", *OVERRIDABLE])
        msg = f"{origin}: unknown setting {unknown[0]!r}, use {choices}"
        raise SettingsError(msg)
    files = table.get("files")
    if isinstance(files, str):
        files = [files]
    if not files or table.keys() == {"files"}:
        msg = f"{origin}: it needs files, and one of {_choices(OVERRIDABLE)}"
        raise SettingsError(msg)
    values: dict[str, Any] = {
        OVERRIDABLE[key]: _convert(key, value, f"{origin}: {key}")
        for key, value in table.items()
        if key != "files"
    }
    if not isinstance(files, list) or not all(isinstance(file, str) for file in files):
        msg = f"{origin}: files: expected a list of strings, not {files!r}"
        raise SettingsError(msg)
    return Override(files=tuple(files), **values)


def _check_kinds(comments: Iterable[str], docstrings: Iterable[str]) -> None:
    for value in comments:
        if value not in list(Comments) and not value.startswith("#"):
            msg = (
                f"{value!r} is not one of {_choices(Comments)}, "
                "or a pattern that starts with #"
            )
            raise SettingsError(msg)
    for value in docstrings:
        scope, separator, part = value.rpartition(":")
        if part not in list(Docstrings):
            msg = f"{part!r} is not one of {_choices(Docstrings)}"
            raise SettingsError(msg)
        if separator and scope not in SCOPES:
            msg = f"{scope!r} is not one of {_choices(SCOPES)}"
            raise SettingsError(msg)


def _convert(key: str, value: object, origin: str) -> object:
    match key, value:
        case _, str() if key not in SIZES | PATTERNS:
            return _convert(key, _split(key, value), origin)
        case _, list() if key in SIZES:
            pass
        case _, list() if all(isinstance(v, str) for v in value):
            if key in PATTERNS:
                return tuple(value)
            chosen = tuple(v for v in value if v != NONE)
            if key in NAMES:
                return chosen
            try:
                replace(Settings(), **{KEYS[key]: chosen})
            except SettingsError as error:
                msg = f"{origin}: {error}"
                raise SettingsError(msg) from error
            return chosen
        case _, int() if key in SIZES and not isinstance(value, bool) and value >= 0:
            return value
        case _, str() if key in SIZES:
            try:
                return parse_size(value)
            except ValueError as error:
                msg = f"{origin}: {error}"
                raise SettingsError(msg) from error
        case _:
            pass
    wanted = "a size" if key in SIZES else "a list of strings"
    msg = f"{origin}: expected {wanted}, not {value!r}"
    raise SettingsError(msg)


def _split(key: str, text: str) -> str | list[str]:
    """Divide a list that is written on one line."""
    if key in SIZES:
        return text
    return [part.strip() for part in text.split(",") if part.strip()]


def _choices(values: Iterable[object]) -> str:
    return ", ".join(str(value) for value in values)
