"""The steps of a release that need more than one command. Nothing here publishes."""

import argparse
import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).parent.parent
CHANGELOG = ROOT / "CHANGELOG.md"
CHANGES = ROOT / "changes"
SOURCE = ROOT / "src" / "slimify" / "__init__.py"
# This page shows how to use the action and the hook, which are chosen by tag.
PINNED = ROOT / "docs" / "limits.md"

VERSION = re.compile(r"\d+\.\d+\.\d+(rc\d+)?")
ASSIGNMENT = re.compile(r'^(__version__ = ")([^"]+)(")$', re.MULTILINE)
PIN = re.compile(r"(uses: valentincalomme/slimify@|\brev: )(?:main|v[\w.]+)")


class ReleaseError(Exception):
    """Something has to be fixed before this version can be released."""


def validate(version: str) -> None:
    """Refuse a version that isn't written the way PyPI writes it."""
    if not VERSION.fullmatch(version):
        msg = f"{version} is not a version such as 0.1.0 or 0.1.0rc0."
        raise ReleaseError(msg)


def section(changelog: str, version: str) -> str:
    """Return the text under the heading of a version, without that heading."""
    heading = rf"^## {re.escape(version)} \([\d-]+\)\n(.*?)(?=^## |\Z)"
    match = re.search(heading, changelog, re.MULTILINE | re.DOTALL)
    return match[1].strip() if match else ""


def towncrier(*args: str) -> str:
    """Run towncrier, which puts the files in `changes` together."""
    # On Windows, its output is not UTF-8 by default.
    command = [sys.executable, "-X", "utf8", "-m", "towncrier", "build", *args]
    result = subprocess.run(
        command, cwd=ROOT, capture_output=True, encoding="utf-8", check=False
    )
    if result.returncode:
        raise ReleaseError((result.stdout + result.stderr).strip())
    return result.stdout


def pending(version: str) -> str:
    """Return the changes that are not in the changelog yet."""
    if not any(path.name != "README.md" for path in CHANGES.glob("*.md")):
        msg = "There are no changes to release. Add them with `just change`."
        raise ReleaseError(msg)
    return section(towncrier("--draft", "--version", version), version)


def notes(version: str) -> str:
    """Return what the release notes on GitHub say about a version.

    The changes of a trial version such as 0.2.0rc0 are not in the changelog yet.
    """
    if "rc" in version:
        return pending(version) + "\n"
    text = section(CHANGELOG.read_text(encoding="utf-8"), version)
    if not text:
        msg = f"CHANGELOG.md says nothing about {version}."
        raise ReleaseError(msg)
    return text + "\n"


def current(source: str) -> str:
    """Return the version in the source code, the only place that has it."""
    match = ASSIGNMENT.search(source)
    if not match:
        msg = f'{SOURCE.name} has no line such as __version__ = "0.1.0".'
        raise ReleaseError(msg)
    return match[2]


def bump(source: str, version: str) -> str:
    """Set the version in the source code."""
    current(source)
    return ASSIGNMENT.sub(rf"\g<1>{version}\g<3>", source)


def pin(page: str, version: str) -> str:
    """Let the examples for the action and the hook use the tag of a version.

    They keep the last real release when a trial version comes out.
    """
    return page if "rc" in version else PIN.sub(rf"\g<1>v{version}", page)


def check(tag: str, version: str, expected: str, repository: str | None) -> None:
    """Refuse a tag that doesn't fit the version or the repository."""
    validate(version)
    if tag != f"v{version}":
        msg = f"{tag} does not match the version in {SOURCE.name} ({version})."
        raise ReleaseError(msg)
    if repository and expected != f"https://github.com/{repository}":
        msg = (
            f"This repository is {repository}, but pyproject.toml says {expected}. "
            "PyPI only accepts a release from the repository that it knows."
        )
        raise ReleaseError(msg)


def on_main() -> bool:
    """Tell whether the current commit is part of main."""
    command = ["git", "merge-base", "--is-ancestor", "HEAD", "origin/main"]
    return subprocess.run(command, cwd=ROOT, check=False).returncode == 0


def prepare(version: str) -> None:
    """Change the changelog, the version and the documentation for a release."""
    validate(version)
    if section(CHANGELOG.read_text(encoding="utf-8"), version):
        msg = f"CHANGELOG.md already has {version}."
        raise ReleaseError(msg)
    # Work everything out first, so that an error leaves all files as they are.
    pending(version)
    changes = {
        SOURCE: bump(SOURCE.read_text(encoding="utf-8"), version),
        PINNED: pin(PINNED.read_text(encoding="utf-8"), version),
    }
    if "rc" not in version:
        # Also removes the files in `changes`
        towncrier("--yes", "--version", version)
    for path, text in changes.items():
        path.write_text(text, encoding="utf-8", newline="\n")


def main() -> None:
    """Run one step."""
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, argument in (
        ("prepare", "version"),
        ("notes", "version"),
        ("check", "tag"),
    ):
        commands.add_parser(name).add_argument(argument)
    args = parser.parse_args()
    if args.command == "prepare":
        prepare(args.version)
    elif args.command == "notes":
        sys.stdout.write(notes(args.version))
    else:
        project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        version = current(SOURCE.read_text(encoding="utf-8"))
        repository = os.environ.get("GITHUB_REPOSITORY")
        check(args.tag, version, project["project"]["urls"]["Repository"], repository)
        notes(version)
        if not on_main():
            msg = f"{args.tag} is not on main. Releases come from main."
            raise ReleaseError(msg)


if __name__ == "__main__":
    try:
        main()
    except ReleaseError as error:
        prefix = "::error::" if os.environ.get("GITHUB_ACTIONS") else ""
        sys.exit(f"{prefix}{error}")
