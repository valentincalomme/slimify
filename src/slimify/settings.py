"""Settings, and where they come from: options, the environment or a file."""

import enum
import os
import re
import tomllib
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

__all__ = ["Comments", "Docstrings", "Settings", "SettingsError", "load_settings"]

# The first one with settings counts, so a file for slimify alone wins over
# pyproject.toml.
CONFIG_FILES = ("slimify.toml", ".slimify.toml", "pyproject.toml")
# Undoes a setting of the file. An empty environment variable can't do that, because it
# counts as one that isn't set.
NONE = "none"
# PyPI shows sizes in these units, so a limit means the same here and there.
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
class Settings:
    """What to remove from a wheel. The defaults only remove unnecessary files."""

    # Tuples and not lists, so that nothing can change after the check in __post_init__.
    # Why the defaults leave the code alone:
    # https://valentincalomme.github.io/slimify/contributing/decisions/#only-unnecessary-files-go-by-default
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

    def __post_init__(self) -> None:
        """Refuse kinds that don't exist, since they would do nothing."""
        for value in (*self.comments, *self.forbid_comments):
            if value not in list(Comments) and not value.startswith("#"):
                msg = (
                    f"{value!r} is not one of {_choices(Comments)}, "
                    "or a pattern that starts with #"
                )
                raise SettingsError(msg)
        for value in self.docstrings:
            scope, separator, part = value.rpartition(":")
            if part not in list(Docstrings):
                msg = f"{part!r} is not one of {_choices(Docstrings)}"
                raise SettingsError(msg)
            if separator and scope not in SCOPES:
                msg = f"{scope!r} is not one of {_choices(SCOPES)}"
                raise SettingsError(msg)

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
        return bool(self.comments or self.docstrings)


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
        for key, value in (_read_config(path) or {}).items():
            if key not in KEYS:
                msg = f"{path.name}: unknown setting {key!r}, use {_choices(KEYS)}"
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
