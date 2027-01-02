"""A small package to slim in the tests and in the documentation."""

import base64
import csv
import hashlib
import io
import re
import zipfile
from collections.abc import Mapping, Sequence
from pathlib import Path

from slimify.slimming import SlimReport

WHEEL_NAME = "greetings-1.0-py3-none-any.whl"
RECORD = "greetings-1.0.dist-info/RECORD"

CORE = '''\
# Copyright 2026 The greetings authors
# SPDX-License-Identifier: MIT

"""Greet people in several languages."""

import json
from importlib import resources


# Kept in a file, so that translators don't need to touch the code.
def _load():
    path = resources.files("greetings") / "words.json"
    return json.loads(path.read_text(encoding="utf-8"))  # always UTF-8


def greet(name: str, language: str = "en") -> str:
    """Greet someone by name.

    The name is used as it is, so # signs and "quotes" are fine.

    Args:
        name: Who to greet.
        language: The code of a language, such as "en" or "fr".

    Returns:
        The greeting, ready to print.

    Raises:
        ValueError: If the language is not supported.

    Example:
        greet("Ada", language="fr")
    """
    words = _load()
    if language not in words:
        # Name the supported ones, that is what people look for next.
        raise ValueError(f"unknown language, use one of: {', '.join(sorted(words))}")
    return f"{words[language]}, {name}!  #{len(name)}"
'''

CLI = '''\
"""Print a greeting."""

import argparse

from greetings.core import greet


def main() -> None:
    """Run the command."""
    parser = argparse.ArgumentParser(prog="greet", description=__doc__)
    parser.add_argument("name")
    parser.add_argument("--language", default="en")  # a code, not a name
    options = parser.parse_args()
    print(greet(options.name, options.language))
'''

TESTS = '''\
"""Tests that ship with the package by accident."""

import pytest

from greetings import greet


@pytest.mark.parametrize("language", ["en", "fr", "nl"])
def test_greets_by_name(language):
    assert "Ada" in greet("Ada", language)


def test_unknown_language():
    with pytest.raises(ValueError, match="unknown language"):
        greet("Ada", "xx")
'''

FILES = {
    "greetings/__init__.py": (
        '"""Greetings."""\n\nfrom greetings.core import greet\n\n__all__ = ["greet"]\n'
    ),
    "greetings/cli.py": CLI,
    "greetings/core.py": CORE,
    "greetings/py.typed": "",
    "greetings/words.json": '{"en": "Hello", "fr": "Bonjour", "nl": "Hallo"}\n',
    "greetings/tests/__init__.py": "",
    "greetings/tests/test_core.py": TESTS,
    "greetings/tests/names.csv": "".join(
        f"{n},{hashlib.sha256(str(n).encode()).hexdigest()}\n" for n in range(40)
    ),
    "greetings-1.0.dist-info/METADATA": (
        "Metadata-Version: 2.1\nName: greetings\nVersion: 1.0\n"
    ),
    "greetings-1.0.dist-info/WHEEL": (
        "Wheel-Version: 1.0\nGenerator: hatchling 1.33.0\nRoot-Is-Purelib: true\n"
        "Tag: py3-none-any\n"
    ),
    "greetings-1.0.dist-info/entry_points.txt": (
        "[console_scripts]\ngreet = greetings.cli:main\n"
    ),
}


def build_wheel(
    directory: Path,
    extra: Mapping[str, str | bytes] | None = None,
    version: str = "1.0",
) -> Path:
    """Build the wheel, with a complete RECORD, and with extra files if given."""
    directory.mkdir(parents=True, exist_ok=True)
    wheel = directory / WHEEL_NAME.replace("1.0", version)
    info = f"greetings-{version}.dist-info"
    record = io.StringIO()
    writer = csv.writer(record, lineterminator="\n")
    with zipfile.ZipFile(wheel, "w") as archive:

        def add(path: str, data: bytes) -> None:
            info = zipfile.ZipInfo(path, (2026, 1, 2, 3, 4, 6))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data)

        for name, content in {**FILES, **(extra or {})}.items():
            path = name.replace("greetings-1.0.dist-info", info)
            data = content.encode() if isinstance(content, str) else content
            add(path, data)
            writer.writerow([path, f"sha256={digest(data)}", len(data)])
        writer.writerow([f"{info}/RECORD", "", ""])
        add(f"{info}/RECORD", record.getvalue().encode())
    return wheel


def retag_wheel(wheel: Path, tags: str) -> Path:
    """Say in the name of a wheel where it runs, as in `py3-none-win_amd64`."""
    # Not `rename`, which fails on Windows if a test does this twice.
    name = wheel.name.removesuffix("-py3-none-any.whl")
    return wheel.replace(wheel.with_name(f"{name}-{tags}.whl"))


def build_package(
    directory: Path,
    name: str,
    size: int,
    requires: Sequence[str] = (),
    code: str = "",
) -> Path:
    """Build a wheel that needs others, with about this many bytes of data."""
    directory.mkdir(parents=True, exist_ok=True)
    wheel = directory / f"{name}-1.0-py3-none-any.whl"
    info = f"{name}-1.0.dist-info"
    lines = ["Metadata-Version: 2.1", f"Name: {name}", "Version: 1.0"]
    lines += [f"Requires-Dist: {requirement}" for requirement in requires]
    lines += [
        f"Provides-Extra: {extra}"
        for extra in sorted(set(re.findall(r"extra == '(\w+)'", "\n".join(lines))))
    ]
    with zipfile.ZipFile(wheel, "w") as archive:
        archive.writestr(f"{name}.py", f"{code}\n# {'x' * size}")
        archive.writestr(f"{info}/METADATA", "\n".join(lines))
        archive.writestr(f"{info}/WHEEL", FILES["greetings-1.0.dist-info/WHEEL"])
        archive.writestr(f"{info}/RECORD", "")
    return wheel


def digest(data: bytes) -> str:
    """Return a hash in the notation that RECORD uses."""
    raw = hashlib.sha256(data).digest()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def read_wheel(wheel: Path) -> dict[str, bytes]:
    """Return the contents of every file in a wheel."""
    with zipfile.ZipFile(wheel) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


def written(report: SlimReport) -> Path:
    """Return the new wheel."""
    assert report.output is not None, "no wheel was written"
    return report.output
