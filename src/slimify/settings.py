"""Settings, and where they come from: options, the environment or a file."""

import contextlib
import enum
import itertools
import logging
import os
import re
import tomllib
import urllib.parse
from collections.abc import Collection, Container, Iterable, Iterator, Mapping
from dataclasses import dataclass, field, fields, replace
from fnmatch import fnmatchcase
from pathlib import Path, PurePosixPath
from typing import Any

from slimify._log import redact

__all__ = [
    "Code",
    "Comments",
    "Docstrings",
    "Found",
    "Override",
    "Settings",
    "SettingsError",
    "UnmatchedPattern",
    "load_settings",
]

_LOG = logging.getLogger(__name__)

# The first one with settings counts, so a file for slimify alone wins over
# pyproject.toml. The others have the names and the order that mise has for its files:
# https://mise.jdx.dev/configuration.html#mise-toml
CONFIG_FILES = (
    ".slimify.toml",
    "slimify.toml",
    "slimify/config.toml",
    ".slimify/config.toml",
    ".config/slimify.toml",
    ".config/slimify/slimify.toml",
    ".config/slimify/config.toml",
    "pyproject.toml",
)
# Undoes a setting of the file. An empty environment variable can't do that, because it
# counts as one that isn't set.
NONE = "none"
# PyPI shows sizes in these units, so a limit means the same here and there.
KILOBYTE = 1000
UNITS = {"b": 1, "kb": KILOBYTE, "mb": KILOBYTE**2, "gb": KILOBYTE**3}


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


class Code(enum.StrEnum):
    """Parts of the code to remove. Each of them changes what the program can do."""

    ASSERTS = "asserts"
    """Statements with `assert`, as `python -O` does."""
    DEBUG_LOGS = "debug-logs"
    """Calls such as `logger.debug(...)`."""
    OTHER_VERSIONS = "other-versions"
    """Code for versions of Python that the wheel can't be installed on."""
    OTHER_SYSTEMS = "other-systems"
    """The same for operating systems."""
    FOR_TYPE_CHECKERS = "type-checking"
    """Code behind `if TYPE_CHECKING`, which only runs in a type checker."""
    LOCAL_HINTS = "local-hints"
    """Type hints of variables in functions, which Python never looks at."""
    FUNCTION_HINTS = "function-hints"
    """Type hints of parameters and results."""
    SPACES = "spaces"
    """Spaces that Python doesn't need, also those that indent the code."""
    LINES = "lines"
    """Empty lines, and line breaks between brackets. This moves the lines below."""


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
    code: tuple[str, ...] | None = None

    def __post_init__(self) -> None:
        """Refuse the same mistakes as in the settings for all files."""
        comments = (*(self.comments or ()), *(self.forbid_comments or ()))
        _check_kinds(comments, self.docstrings or (), self.code or ())


@dataclass(frozen=True)
class Found:
    """A value of a setting, and the place that it is from."""

    # Left out of the repr, because it can be an address with a password.
    value: object = field(repr=False)
    origin: str
    """Where it was found, written like in `Settings.origins`."""


# How the value of a setting is written, as the metadata of its field in Settings. The
# key, option and variable follow from the name of that field, so nothing lists them.
CHOICES = {"written": "choices"}
PATTERNS = {"written": "patterns"}
NAMES = {"written": "names"}
SIZE = {"written": "size"}
ADDRESS = {"written": "address"}


@dataclass(frozen=True)
class Settings:
    """What to remove from a wheel. The defaults only remove unnecessary files."""

    # Tuples and not lists, so that nothing can change after the check in __post_init__.
    # Why the defaults leave the code alone:
    # https://valentincalomme.github.io/slimify/contributing/decisions/#only-unnecessary-files-go-by-default
    comments: tuple[str, ...] = field(default=(), metadata=CHOICES)
    """Kinds from `Comments`, or patterns such as `# region*`."""
    docstrings: tuple[str, ...] = field(default=(), metadata=CHOICES)
    """Parts from `Docstrings`, for all docstrings or for a scope: `private:all`."""
    code: tuple[str, ...] = field(default=(), metadata=CHOICES)
    """Kinds from `Code`."""
    keep: tuple[str, ...] = field(default=(), metadata=PATTERNS)
    """Patterns of files to leave alone, such as `demo/tests/public/*`."""
    remove: tuple[str, ...] = field(default=(), metadata=PATTERNS)
    """Patterns of extra files to remove."""
    max_size: int | None = field(default=None, metadata=SIZE)
    """The largest size that `slimify check` accepts, in bytes."""
    max_total_size: int | None = field(default=None, metadata=SIZE)
    """The same for the wheel and its dependencies together."""
    include_dependencies: tuple[str, ...] = field(default=(), metadata=NAMES)
    """If given, only these count for the total, with everything that they need."""
    exclude_dependencies: tuple[str, ...] = field(default=(), metadata=NAMES)
    """These don't count for the total, and neither does what only they need."""
    forbid_comments: tuple[str, ...] = field(default=(), metadata=CHOICES)
    """Comments that `slimify check` doesn't accept, written like `comments`."""
    # Left out of the repr, because the address can hold a password.
    index_url: str | None = field(default=None, repr=False, metadata=ADDRESS)
    """The package index to look up packages in, instead of the one pip is set up for.

    With a password in it, this is as secret as the password.
    """
    overrides: tuple[Override, ...] = ()
    """Exceptions for some files. If several set the same thing, the last one wins."""
    # Two settings with the same values are equal, wherever these come from.
    origins: Mapping[str, str] = field(default_factory=dict, compare=False, repr=False)
    """Where `load_settings` found each value: `slimify.toml` or `--keep`, by key."""

    replaced: Mapping[str, tuple[Found, ...]] = field(
        default_factory=dict, compare=False, repr=False
    )
    """The values that lost, by key. The one that would be used next comes first."""

    def __post_init__(self) -> None:
        """Refuse kinds that don't exist, since they would do nothing."""
        comments = (*self.comments, *self.forbid_comments)
        _check_kinds(comments, self.docstrings, self.code)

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

    def docstring_parts(self, scopes: Container[str]) -> set[str]:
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
            part.comments or part.code for part in (self, *self.overrides)
        )

    @property
    def changes_docstrings(self) -> bool:
        """Whether docstrings can change in any module."""
        return any(part.docstrings for part in (self, *self.overrides))

    @property
    def forbids_comments(self) -> bool:
        """Whether `slimify check` has to look for comments in any module."""
        return any(part.forbid_comments for part in (self, *self.overrides))


def _find_keys(*written: Mapping[str, str]) -> dict[str, str]:
    """Return the settings that are written like this, by the key that a file uses."""
    return {
        setting.name.replace("_", "-"): setting.name
        for setting in fields(Settings)
        if setting.metadata in written
    }


KEYS = _find_keys(CHOICES, PATTERNS, NAMES, SIZE, ADDRESS)
SIZES = _find_keys(SIZE).keys()
ADDRESSES = _find_keys(ADDRESS).keys()
LISTS_OF_PATTERNS = _find_keys(PATTERNS).keys()
LISTS_OF_NAMES = _find_keys(NAMES).keys()
# Not in KEYS, because only a file can hold it. An option or a variable has one value,
# and an override needs several that belong together.
OVERRIDES = "overrides"
OVERRIDABLE = {
    key: name
    for key, name in KEYS.items()
    if name in {setting.name for setting in fields(Override)}
}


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
    file = ""
    overrides: tuple[Override, ...] = ()
    # From the place that wins over nothing to the one that wins over all others
    found: list[tuple[str, Found]] = []

    path = Path(config) if config is not None else _find_config(Path(directory))
    if path is None:
        where = Path(directory).resolve()
        _LOG.debug("no settings in %s of %s", _choices(CONFIG_FILES), where)
    else:
        _LOG.debug("reading settings from %s", path.resolve())
        file = _name_config(path, directory)
        content, overrides = _convert_file(path, file)
        found += [(key, Found(value, file)) for key, value in content.items()]

    for key, name in KEYS.items():
        variable = f"SLIMIFY_{name.upper()}"
        if text := environ.get(variable):
            value = _convert(key, _split(key, text), variable)
            found.append((key, Found(value, variable)))

    for key, given in (options or {}).items():
        option = f"--{key}"
        found.append((key, Found(_convert(key, given, option), option)))

    places: dict[str, tuple[Found, ...]] = {}
    for key, place in found:
        places[key] = (place, *places.get(key, ()))
    used = {key: first for key, (first, *_) in places.items()}
    values: dict[str, Any] = {KEYS[key]: one.value for key, one in used.items()}
    origins = {key: one.origin for key, one in used.items()}
    if overrides:
        origins[OVERRIDES] = file
    return Settings(
        **values,
        overrides=overrides,
        origins=origins,
        replaced={key: tuple(rest) for key, (_, *rest) in places.items() if rest},
    )


def _convert_file(
    path: Path, name: str
) -> tuple[dict[str, object], tuple[Override, ...]]:
    """Return the settings in a file by key, and the overrides."""
    content = dict(_read_config(path, name) or {})
    overrides = _convert_overrides(content.pop(OVERRIDES, []), f"{name}: {OVERRIDES}")
    values: dict[str, object] = {}
    for key, value in content.items():
        if key not in KEYS:
            choices = _choices([*KEYS, OVERRIDES])
            msg = f"{name}: unknown setting {key!r}, use {choices}"
            raise SettingsError(msg)
        origin = f"{name}: {key}"
        values[key] = converted = _convert(key, value, origin)
        # These files are usually committed, and often end up in a public place.
        if key in ADDRESSES and urllib.parse.urlsplit(str(converted)).password:
            msg = (
                f"{origin}: leave the password out of this file, and set "
                f"SLIMIFY_{KEYS[key].upper()} to the address with the password"
            )
            raise SettingsError(msg)
    return values, overrides


def find_repeated(settings: Settings) -> Iterator[tuple[str, str, str]]:
    """Yield each key that two places give the same value, with both places.

    >>> settings = load_settings(
    ...     {"comments": ["all"]}, environ={"SLIMIFY_COMMENTS": "all"}, directory="none"
    ... )
    >>> list(find_repeated(settings))
    [('comments', '--comments', 'SLIMIFY_COMMENTS')]
    """
    for key, others in settings.replaced.items():
        used = Found(getattr(settings, KEYS[key]), settings.origins[key])
        for one, other in itertools.pairwise([used, *others]):
            if is_same(one.value, other.value):
                yield key, one.origin, other.origin


def is_same(one: object, other: object) -> bool:
    """Compare two values of a setting. The order of a list makes no difference."""
    if isinstance(one, tuple) and isinstance(other, tuple):
        return set(one) == set(other)
    return one == other


def find_unused_files(directory: str | os.PathLike[str] = ".") -> list[str]:
    """Return the files with settings, except for the first, which is the one in use."""
    found = [name for name in CONFIG_FILES if Path(directory, name).is_file()]
    if len(found) > 1 and found[-1] == "pyproject.toml":
        # Another file is in use, so a mistake in this one is not for slimify to report.
        with contextlib.suppress(SettingsError):
            if _read_config(Path(directory, found[-1]), found[-1]) is not None:
                return found[1:]
        found.pop()
    return found[1:]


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


def format_size(size: int) -> str:
    """Format a number of bytes, in the decimal units that PyPI uses.

    >>> format_size(999), format_size(17_710_292)
    ('999 B', '17.7 MB')
    """
    if size < KILOBYTE:
        return f"{size} B"
    value = size / KILOBYTE
    for unit in ("kB", "MB"):
        if round(value, 1) < KILOBYTE:
            return f"{value:.1f} {unit}"
        value /= KILOBYTE
    return f"{value:.1f} GB"


def matches(path: PurePosixPath, patterns: Iterable[str]) -> bool:
    """Tell whether a pattern matches a file, or a directory that it is in.

    >>> matches(PurePosixPath("demo/tests/data/a.csv"), ["demo/tests"])
    True
    """
    names = [str(part) for part in (path, *path.parents[:-1])]
    return any(
        fnmatchcase(name, pattern.rstrip("/")) for pattern in patterns for name in names
    )


@dataclass(frozen=True)
class UnmatchedPattern:
    """A pattern in the settings that matches no file, maybe by a typing mistake."""

    setting: str
    """The key that it is in: `keep`, `remove` or `overrides`."""
    pattern: str


def find_unmatched(
    settings: Settings, paths: Collection[PurePosixPath]
) -> tuple[UnmatchedPattern, ...]:
    """Return the patterns that match none of these files.

    >>> settings = Settings(keep=("demo/core.py", "demo/cor.py"))
    >>> find_unmatched(settings, [PurePosixPath("demo/core.py")])
    (UnmatchedPattern(setting='keep', pattern='demo/cor.py'),)
    """
    given = [
        (key, pattern)
        for key, name in KEYS.items()
        if key in LISTS_OF_PATTERNS
        for pattern in getattr(settings, name)
    ]
    given += [(OVERRIDES, file) for part in settings.overrides for file in part.files]
    return tuple(
        UnmatchedPattern(key, pattern)
        # Several overrides can be for the same files, and saying it once is enough.
        for key, pattern in dict.fromkeys(given)
        if not any(matches(path, [pattern]) for path in paths)
    )


def _find_config(directory: Path) -> Path | None:
    for name in CONFIG_FILES:
        path = directory / name
        if path.is_file() and _read_config(path, name) is not None:
            return path
    return None


def _name_config(path: Path, directory: str | os.PathLike[str]) -> str:
    """Return how to call a settings file, in messages that people may share.

    There can be files with the same name in several directories, so the name alone is
    not enough. But a full path often holds the name of a user.
    """
    if path.is_relative_to(directory):
        path = path.relative_to(directory)
    return path.name if path.is_absolute() else path.as_posix()


def _read_config(path: Path, name: str) -> dict[str, object] | None:
    """Return the settings in a file, or None for a `pyproject.toml` without any."""
    try:
        content = tomllib.loads(path.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as error:
        msg = f"{name}: {error}"
        raise SettingsError(msg) from error
    if path.name != "pyproject.toml":
        return content
    table = content.get("tool", {}).get("slimify")
    if table is not None and not isinstance(table, dict):
        msg = f"{name}: tool.slimify is not a table"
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


def _check_kinds(
    comments: Iterable[str], docstrings: Iterable[str], code: Iterable[str]
) -> None:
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
    for value in code:
        if value not in list(Code):
            msg = f"{value!r} is not one of {_choices(Code)}"
            raise SettingsError(msg)


def _convert(key: str, value: object, origin: str) -> object:
    """Check a value from one of the places, and return it as `Settings` needs it."""
    _LOG.debug("%s is %s", origin, redact(repr(value)))
    if key in ADDRESSES:
        return _check_address(value, origin)
    if key in SIZES:
        return _convert_size(value, origin)
    return _convert_list(key, value, origin)


def _convert_size(value: object, origin: str) -> int:
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return value
    if isinstance(value, str):
        try:
            return parse_size(value)
        except ValueError as error:
            msg = f"{origin}: {error}"
            raise SettingsError(msg) from error
    msg = f"{origin}: expected a size, not {value!r}"
    raise SettingsError(msg)


def _convert_list(key: str, value: object, origin: str) -> tuple[str, ...]:
    if isinstance(value, str) and key not in LISTS_OF_PATTERNS:
        value = _split(key, value)
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        msg = f"{origin}: expected a list of strings, not {value!r}"
        raise SettingsError(msg)
    if key in LISTS_OF_PATTERNS:
        return tuple(value)
    chosen = tuple(v for v in value if v != NONE)
    if key not in LISTS_OF_NAMES:
        try:
            replace(Settings(), **{KEYS[key]: chosen})
        except SettingsError as error:
            msg = f"{origin}: {error}"
            raise SettingsError(msg) from error
    return chosen


def _check_address(value: object, origin: str) -> str:
    """Return the address of a package index, if it is one that pip understands."""
    if isinstance(value, str):
        address = value.strip()
        try:
            scheme = urllib.parse.urlsplit(address).scheme
        except ValueError:
            scheme = ""
        if scheme in {"https", "http", "file"}:
            return address
    # Without the value, which can hold a password.
    msg = f"{origin}: expected an address, such as https://example.org/simple"
    raise SettingsError(msg)


def _split(key: str, text: str) -> str | list[str]:
    """Divide a list that is written on one line."""
    if key in SIZES | ADDRESSES:
        return text
    return [part.strip() for part in text.split(",") if part.strip()]


def _choices(values: Iterable[object]) -> str:
    return ", ".join(str(value) for value in values)
