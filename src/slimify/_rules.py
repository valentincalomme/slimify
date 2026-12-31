"""Rules that decide which files look unnecessary, based on their path alone.

They may be wrong about a file that the package uses, because `inspection` checks that.
"""

# The reasons for rules that are absent on purpose are also in
# https://valentincalomme.github.io/slimify/contributing/files/#step-1-look-at-the-path

import enum
import re
from collections.abc import Container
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
# Licences are absent on purpose: many ask that everyone who gets the code gets them
# too.
DOC_NAMES = (
    "readme",
    "changelog",
    "changes",
    "history",
    "contributing",
    "code_of_conduct",
)
DOC_SUFFIXES = (".md", ".rst", ".txt")
DOC_FILES = re.compile(
    rf"({'|'.join(DOC_NAMES)})({'|'.join(map(re.escape, DOC_SUFFIXES))})?",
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


def categorize(path: PurePosixPath, siblings: Container[str]) -> Category | None:
    """Return the category of a file that looks unnecessary, or None.

    `siblings` holds every path in the wheel. A `.pyc` file next to no `.py` file
    is the only copy of that module, so it is not flagged.

    >>> categorize(PurePosixPath("demo/tests/data.json"), frozenset())
    <Category.TESTS: 'tests'>
    >>> categorize(PurePosixPath("demo/core.py"), frozenset())
    """
    directories = set(path.parts[:-1])

    # The first match counts. Bytecode is first, because nothing can need it, and that
    # is also true for the bytecode of tests.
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


def is_test_filename(path: PurePosixPath) -> bool:
    """Tell whether a module is named like a test, wherever it is.

    >>> is_test_filename(PurePosixPath("demo/test_core.py"))
    True
    """
    return path.suffix == ".py" and (
        path.stem.startswith("test_") or path.stem.endswith("_test")
    )
