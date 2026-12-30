"""Rules that decide which files look unnecessary, based on their path alone."""

import enum
import re
from collections.abc import Iterable
from fnmatch import fnmatchcase
from pathlib import PurePosixPath


class Category(enum.StrEnum):
    """Why a file looks unnecessary in a wheel."""

    TESTS = "tests"
    DOCS = "docs"
    SOURCES = "sources"
    BYTECODE = "bytecode"
    LEFTOVERS = "leftovers"
    CHOSEN = "chosen"
    """The user asked to remove it."""


TEST_DIRECTORIES = frozenset({"test", "tests"})
DOC_DIRECTORIES = frozenset(
    {
        "_examples",
        "benchmarks",
        "doc",
        "docs",
        "example",
        "examples",
    }
)
DOC_FILES = re.compile(
    r"(readme|changelog|changes|history|contributing|code_of_conduct)(\.(md|rst|txt))?",
    re.IGNORECASE,
)
# Headers and .pxd files are absent on purpose: other packages compile against them.
# So do they with anything in an `include` directory, whatever its suffix.
SOURCE_SUFFIXES = frozenset(
    {
        ".c",
        ".cc",
        ".cpp",
        ".cxx",
        ".f",
        ".f90",
        ".o",
        ".obj",
        ".pxi",
        ".pyx",
        ".rs",
        ".tp",
    }
)
LEFTOVER_DIRECTORIES = frozenset(
    {
        ".git",
        ".github",
        ".hypothesis",
        ".idea",
        ".ipynb_checkpoints",
        ".mypy_cache",
        ".nox",
        ".pytest_cache",
        ".ruff_cache",
        ".tox",
        ".vscode",
    }
)
# Every build backend has its own files, and none of them matter after the build.
# CMakeLists.txt is absent on purpose: CMake and others read theirs while running.
LEFTOVER_FILES = (
    "*.bak",
    "*.orig",
    "*.rej",
    "*.swp",
    "*~",
    ".coverage",
    ".coveragerc",
    ".DS_Store",
    ".editorconfig",
    ".env",
    ".gitattributes",
    ".gitignore",
    ".gitkeep",
    ".gitmodules",
    ".pre-commit-config.yaml",
    "Cargo.lock",
    "Cargo.toml",
    "MANIFEST.in",
    "Makefile",
    "Thumbs.db",
    "flit.ini",
    "hatch.toml",
    "hatch_build.py",
    "meson.build",
    "meson.options",
    "meson_options.txt",
    "noxfile.py",
    "pdm.lock",
    "pdm_build.py",
    "poetry.lock",
    "pyproject.toml",
    "setup.cfg",
    "setup.py",
    "tox.ini",
    "uv.lock",
)


def categorize(path: PurePosixPath, siblings: frozenset[str]) -> Category | None:
    """Return the category of a file that looks unnecessary, or None.

    `siblings` holds every path in the wheel. A `.pyc` file next to no `.py` file
    is the only copy of that module, so it is not flagged.

    >>> categorize(PurePosixPath("demo/tests/data.json"), frozenset())
    <Category.TESTS: 'tests'>
    >>> categorize(PurePosixPath("demo/core.py"), frozenset())
    """
    directories = set(path.parts[:-1])

    if "__pycache__" in directories or (
        path.suffix in {".pyc", ".pyo"} and str(path.with_suffix(".py")) in siblings
    ):
        return Category.BYTECODE
    if directories & TEST_DIRECTORIES or path.name == "conftest.py":
        return Category.TESTS
    if directories & LEFTOVER_DIRECTORIES or any(
        fnmatchcase(path.name, pattern) for pattern in LEFTOVER_FILES
    ):
        return Category.LEFTOVERS
    if directories & DOC_DIRECTORIES or DOC_FILES.fullmatch(path.name):
        return Category.DOCS
    if path.suffix in SOURCE_SUFFIXES and "include" not in directories:
        return Category.SOURCES
    return None


def matches(path: PurePosixPath, patterns: Iterable[str]) -> bool:
    """Tell whether a pattern matches a file, or a directory that it is in.

    >>> matches(PurePosixPath("demo/tests/data/a.csv"), ["demo/tests"])
    True
    """
    names = [str(part) for part in (path, *path.parents[:-1])]
    return any(
        fnmatchcase(name, pattern.rstrip("/")) for pattern in patterns for name in names
    )


def is_test_filename(path: PurePosixPath) -> bool:
    """Tell whether a module is named like a test, wherever it is.

    >>> is_test_filename(PurePosixPath("demo/test_core.py"))
    True
    """
    return path.suffix == ".py" and (
        path.stem.startswith("test_") or path.stem.endswith("_test")
    )
