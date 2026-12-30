"""Tests for the formats of commits, pull request titles and changelog entries."""

import os
import subprocess
import sys
from pathlib import Path

import formats
import pytest

SCRIPT = Path(formats.__file__)


@pytest.mark.parametrize(
    "headline",
    [
        "feat: add size limits",
        "feat!: remove files by default",
        "fix: read `slimify.toml` on Windows",
        'Revert "feat: add size limits"',
        "docs: " + "x" * 66,
    ],
)
def test_headline_is_accepted(headline: str) -> None:
    """Titles in the format, and the ones that git writes."""
    assert formats.check_headline(headline) == []


@pytest.mark.parametrize(
    "headline",
    [
        "",
        "Add size limits",
        "feature: add size limits",
        "feat(cli): add size limits",
        "Feat: add size limits",
        "feat: Add size limits",
        "feat: add size limits.",
        "feat:add size limits",
        "feat: ",
        "docs: " + "x" * 67,
        "Merge the new commits",
    ],
)
def test_headline_is_refused(headline: str) -> None:
    """One thing is wrong with each of these."""
    assert formats.check_headline(headline)


def test_second_line_of_a_message_is_empty() -> None:
    """Git reads everything before the first empty line as the title."""
    assert formats.check_message("feat: add limits\n\nWheels grow unnoticed.\n") == []
    assert formats.check_message("feat: add limits\nWheels grow unnoticed.\n") == [
        "leave the second line empty"
    ]


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("12.added.md", "Add `slimify badge`.\n"),
        ("12.added.2.md", "Add `slimify badge`."),
        ("+badge.fixed.md", "Fix the badge on Windows."),
        ("12.changed.md", "Limit sizes in kB instead of KiB."),
        ("12.security.md", "Fix reading files outside the wheel."),
    ],
)
def test_change_is_accepted(name: str, text: str) -> None:
    """The name and the text follow the rules for each kind of change."""
    assert formats.check_change(name, text) == []


@pytest.mark.parametrize(
    ("name", "text", "problem"),
    [
        ("12.feature.md", "Add a badge.", "name it after"),
        ("badge.added.md", "Add a badge.", "name it after"),
        ("12.added.txt", "Add a badge.", "name it after"),
        ("12.added.md", "\n", "describe the change"),
        ("12.added.md", "Support badges.", "start with `Add`"),
        ("12.fixed.md", "Fixes the badge.", "start with `Fix`"),
        ("12.changed.md", "limit sizes in kB.", "start with a capital"),
        ("12.added.md", "Add a badge", "end with a period"),
        ("12.added.md", "Add a badge.\n\nAnd more.", "one line"),
        ("12.added.md", "Add " + "x" * 250 + ".", "at most 250"),
    ],
)
def test_change_is_refused(name: str, text: str, problem: str) -> None:
    """A mistake gives one message, which says what to do."""
    problems = formats.check_change(name, text)
    assert len(problems) == 1
    assert problem in problems[0]


def run(
    *args: str, cwd: Path, title: str | None = None
) -> subprocess.CompletedProcess[str]:
    """Run the script the way that the git hook and CI do."""
    env = {name: value for name, value in os.environ.items() if name != "PR_TITLE"}
    if title is not None:
        env["PR_TITLE"] = title
    return subprocess.run(
        [sys.executable, SCRIPT, *args],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.parametrize(
    ("message", "code"),
    [
        ("feat: add a badge\n# Please enter the commit message\n", 0),
        (
            (
                "feat: add a badge\n"
                "# ------------------------ >8 ------------------------\n"
                "diff --git a/a b/a\n"
            ),
            0,
        ),
        ("Merge branch 'main' into badge\n", 0),
        ("fixup! feat: add a badge\n", 0),
        ("# Only comments\n", 0),
        ("Add a badge\n", 1),
    ],
)
def test_hook_reads_the_message_of_git(tmp_path: Path, message: str, code: int) -> None:
    """What git adds is not part of the message, and its own messages are fine."""
    file = tmp_path / "COMMIT_EDITMSG"
    file.write_text(message, encoding="utf-8")
    assert run("message", str(file), cwd=tmp_path).returncode == code


@pytest.fixture
def repository(tmp_path: Path) -> Path:
    """Make a repository where the branch `base` has an old message."""
    git(tmp_path, "init", "--initial-branch=base")
    commit(tmp_path, "Old message")
    git(tmp_path, "switch", "--create=work")
    return tmp_path


def git(repository: Path, *args: str) -> None:
    """Run git with a name and an address, which commits need."""
    options = ("user.name=Test", "user.email=test@example.com", "commit.gpgsign=false")
    settings = [part for option in options for part in ("-c", option)]
    subprocess.run(
        ["git", *settings, *args], cwd=repository, capture_output=True, check=True
    )


def commit(repository: Path, message: str) -> None:
    """Make a commit without any files."""
    git(repository, "commit", "--allow-empty", f"--message={message}")


def test_branch_is_checked_without_its_base_and_merges(repository: Path) -> None:
    """Only new messages have to follow the format."""
    commit(repository, "feat: add a badge\n\nMaintainers can show it.")
    git(repository, "switch", "base")
    commit(repository, "Another old message")
    git(repository, "switch", "work")
    git(repository, "merge", "--no-edit", "base")
    result = run("branch", "base", cwd=repository, title="feat: add a badge")
    assert (result.returncode, result.stderr) == (0, "")


def test_branch_reports_every_problem(repository: Path) -> None:
    """The title and the commits are all in one report."""
    commit(repository, "Add a badge")
    commit(repository, "feat: add a badge")
    commit(repository, "fixup! feat: add a badge")
    result = run("branch", "base", cwd=repository, title="A badge")
    assert result.returncode == 1
    assert "Pull request title: A badge" in result.stderr
    assert ": Add a badge" in result.stderr
    assert ": fixup! feat: add a badge" in result.stderr
    assert result.stderr.count("write it as") == 3


def test_an_empty_title_is_refused(repository: Path) -> None:
    """An empty title is not the same as no title."""
    assert run("branch", "base", cwd=repository, title="").returncode == 1


def test_changes_of_this_repository_have_the_format(tmp_path: Path) -> None:
    """It finds the entries from any directory."""
    result = run("changes", cwd=tmp_path)
    assert (result.returncode, result.stderr) == (0, "")
