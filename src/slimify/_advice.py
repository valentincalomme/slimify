"""Suggests settings that leave unnecessary files out of the build itself."""

import re
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from pathlib import PurePosixPath

from slimify._rules import (
    DOC_DIRECTORIES,
    LEFTOVER_DIRECTORIES,
    TEST_DIRECTORIES,
    Category,
)

# A new module in one of these is unnecessary too. In any other directory it may not
# be, so there only the files themselves are named.
UNNECESSARY_DIRECTORIES = (
    TEST_DIRECTORIES | DOC_DIRECTORIES | LEFTOVER_DIRECTORIES | {"__pycache__"}
)

# Anything else can have a meaning in a pattern or in TOML.
PLAIN_PATH = re.compile(r"[\w./~-]+", re.ASCII)


@dataclass(frozen=True)
class BuildAdvice:
    """How to leave the flagged files out of the next build."""

    generator: str | None
    """What built the wheel, as the wheel itself says."""
    settings: str | None
    """What to add to `pyproject.toml`, or None if that isn't certain."""


@dataclass(frozen=True)
class _Backend:
    """The setting of one build backend. Its patterns start at the project."""

    table: str
    key: str
    prefix: str = "**/"
    """Makes a pattern match in `src` too, because a wheel doesn't tell where it was."""
    only_wheel: bool = True
    """The files stay in the sdist, so a wheel can still be built from that."""
    comment: str = ""


# The names are what each backend writes in the wheel. The others need to know where the
# package is, or can't be tested without a compiler, so the guide covers those:
# https://valentincalomme.github.io/slimify/guides/backends/#leave-tests-out-from-the-start
BACKENDS: Mapping[str, _Backend] = {
    "hatchling": _Backend("tool.hatch.build.targets.wheel", "exclude"),
    # These patterns already match in every directory.
    "uv": _Backend("tool.uv.build-backend", "wheel-exclude", prefix=""),
    "poetry-core": _Backend("tool.poetry", "exclude", only_wheel=False),
    "pdm-backend": _Backend("tool.pdm.build", "excludes", only_wheel=False),
    "flit": _Backend(
        "tool.flit.sdist",
        "exclude",
        only_wheel=False,
        comment="# Only works for a wheel built from the sdist, as `uv build` does",
    ),
}


def advise(
    wheel_metadata: str,
    flagged: Mapping[PurePosixPath, Category],
    others: Iterable[PurePosixPath],
) -> BuildAdvice:
    """Return how to leave the flagged files out, and none of the others.

    `wheel_metadata` is the text of the file `WHEEL`.
    """
    found = re.search(r"^Generator:[ \t]*(\S.*?)\s*$", wheel_metadata, re.MULTILINE)
    if found is None:
        return BuildAdvice(None, None)
    generator = found[1]
    backend = BACKENDS.get(generator.split()[0])
    # Without the sources, nobody could build the package from the sdist.
    if backend is None or (
        not backend.only_wheel and Category.SOURCES in flagged.values()
    ):
        return BuildAdvice(generator, None)
    patterns = _find_patterns(flagged, others)
    if patterns is None:
        return BuildAdvice(generator, None)
    return BuildAdvice(generator, _format(backend, patterns))


def _find_patterns(
    flagged: Iterable[PurePosixPath], others: Iterable[PurePosixPath]
) -> list[str] | None:
    """Return patterns for the flagged files, or None if one isn't certain.

    A pattern can match at any depth. So these are the parts of other paths that it may
    not be equal to: `runs` has parts that follow each other, and `pairs` a directory
    with anything below it.
    """
    tops: set[str] = set()
    runs: set[tuple[str, ...]] = set()
    pairs: set[tuple[str, str]] = set()
    for path in others:
        parts = path.parts
        tops.add(parts[0])
        for start, part in enumerate(parts):
            runs.update(parts[start:end] for end in range(start + 1, len(parts) + 1))
            pairs.update((part, below) for below in parts[start + 1 :])

    groups: dict[tuple[str, str], set[tuple[str, ...]]] = {}
    for path in flagged:
        parts = path.parts
        # Something next to the package is there because a setting includes it. Then
        # changing that setting is better than adding another.
        if parts[0] not in tops or not PLAIN_PATH.fullmatch(str(path)):
            return None
        directories = (
            parts[:end]
            for end in range(2, len(parts))
            if parts[end - 1] in UNNECESSARY_DIRECTORIES
        )
        shortest = next((d for d in directories if d not in runs), parts)
        if shortest in runs:
            return None
        groups.setdefault((parts[0], shortest[-1]), set()).add(shortest)

    patterns: list[str] = []
    for (top, name), paths in groups.items():
        if len(paths) > 1 and (top, name) not in pairs:
            patterns.append(f"{top}/**/{name}")
        else:
            patterns += ["/".join(path) for path in paths]
    return sorted(patterns)


def _format(backend: _Backend, patterns: Collection[str]) -> str:
    texts = [f'"{backend.prefix}{pattern}"' for pattern in patterns]
    value = f"[{texts[0]}]"
    if len(texts) > 1:
        value = "\n".join(["[", *(f"    {text}," for text in texts), "]"])
    lines = [f"[{backend.table}]", f"{backend.key} = {value}"]
    return "\n".join([backend.comment, *lines] if backend.comment else lines)
