"""Check the format of commit messages, pull request titles and changelog entries.

docs/contributing/pull-requests.md describes the formats. This needs nothing but
Python and git.
"""

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

CHANGES = Path(__file__).parent.parent / "changes"

TYPES = ("feat", "fix", "perf", "refactor", "docs", "test", "build", "ci", "chore")
HEADLINE = re.compile(rf"(?:{'|'.join(TYPES)})!?: [a-z].*[^.\s]")
MAX_HEADLINE = 72
# Written by git and by the button on GitHub
REVERT = re.compile(r'(?:Revert|Reapply) ".+"')
# Git makes these too. They disappear before a pull request is merged.
TEMPORARY = ("Merge ", "fixup! ", "squash! ", "amend! ")

# The word that an entry starts with. Changes come in too many kinds for one word.
VERBS = {
    "added": "Add",
    "changed": None,
    "deprecated": "Deprecate",
    "removed": "Remove",
    "fixed": "Fix",
    "security": "Fix",
}
CHANGE_FILE = re.compile(rf"(?:\d+|\+[\w-]+)\.({'|'.join(VERBS)})(?:\.\d+)?\.md")
MAX_ENTRY = 250


def check_headline(headline: str) -> list[str]:
    """Return what is wrong with a pull request title or first line of a commit."""
    if REVERT.fullmatch(headline):
        return []
    problems = []
    if not HEADLINE.fullmatch(headline):
        problems.append(
            "write it as `type: description`, such as `feat: add size limits`. "
            f"The type is one of {', '.join(TYPES)}. The description starts with a "
            "lowercase letter and has no period at the end"
        )
    if len(headline) > MAX_HEADLINE:
        problems.append(
            f"use at most {MAX_HEADLINE} characters instead of {len(headline)}"
        )
    return problems


def check_message(message: str) -> list[str]:
    """Return what is wrong with a whole commit message."""
    headline, _, rest = message.strip().partition("\n")
    problems = check_headline(headline)
    if rest and not rest.startswith("\n"):
        problems.append("leave the second line empty")
    return problems


def clean(message: str) -> str:
    """Remove what git shows in the editor but leaves out of the commit."""
    message = re.split(r"^# -+ >8 -+$", message, maxsplit=1, flags=re.MULTILINE)[0]
    return "\n".join(line for line in message.splitlines() if line[:1] != "#").strip()


def check_change(name: str, text: str) -> list[str]:
    """Return what is wrong with a file that describes a change for the changelog."""
    match = CHANGE_FILE.fullmatch(name)
    if not match:
        return [
            (
                "name it after the pull request and the kind of change, such as "
                f"`12.added.md`. The kind is one of {', '.join(VERBS)}"
            )
        ]
    text = text.strip()
    if not text:
        return ["describe the change"]
    problems = []
    verb = VERBS[match[1]]
    if verb and not text.startswith(f"{verb} "):
        problems.append(f"start with `{verb}`")
    elif not verb and not text[0].isupper():
        problems.append("start with a capital letter")
    if "\n" in text:
        problems.append("put everything on one line")
    if not text.endswith("."):
        problems.append("end with a period")
    if len(text) > MAX_ENTRY:
        problems.append(f"use at most {MAX_ENTRY} characters instead of {len(text)}")
    return problems


def commits(base: str) -> list[tuple[str, str]]:
    """Return the hash and message of each commit since a base, without merges."""
    command = ["git", "log", "--no-merges", "--reverse", "-z", "--format=%h%n%B"]
    result = subprocess.run(
        [*command, f"{base}..HEAD"], capture_output=True, encoding="utf-8", check=True
    )
    found = []
    for entry in filter(None, result.stdout.split("\0")):
        commit, _, message = entry.partition("\n")
        found.append((commit, message.strip()))
    return found


def report(subject: str, problems: list[str]) -> bool:
    """Print what is wrong with something, and tell whether anything is."""
    if problems:
        sys.stderr.write(f"{subject}\n")
        sys.stderr.writelines(f"  - {problem}\n" for problem in problems)
    return bool(problems)


def main() -> int:
    """Run one check."""
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("message", help="a commit message in a file").add_argument(
        "file", type=Path
    )
    commands.add_parser(
        "branch", help="the commits of a branch, and the title in PR_TITLE"
    ).add_argument("base")
    commands.add_parser("changes", help="the entries for the changelog")
    args = parser.parse_args()

    failed = []
    if args.command == "message":
        message = clean(args.file.read_text(encoding="utf-8"))
        # Git refuses an empty message itself.
        if message and not message.startswith(TEMPORARY):
            headline = message.partition("\n")[0]
            failed.append(report(f"Commit: {headline}", check_message(message)))
    elif args.command == "branch":
        title = os.environ.get("PR_TITLE")
        if title is not None:
            failed.append(report(f"Pull request title: {title}", check_headline(title)))
        for commit, message in commits(args.base):
            headline = message.partition("\n")[0]
            subject = f"Commit {commit}: {headline}"
            failed.append(report(subject, check_message(message)))
    else:
        for path in sorted(CHANGES.glob("*")):
            if path.name not in {"README.md", ".gitignore"}:
                text = path.read_text(encoding="utf-8")
                failed.append(
                    report(f"changes/{path.name}", check_change(path.name, text))
                )
    if any(failed):
        sys.stderr.write("docs/contributing/pull-requests.md explains the format.\n")
    return int(any(failed))


if __name__ == "__main__":
    sys.exit(main())
