"""A release only goes out when the tag, the version and the changelog agree."""

import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import release

ROOT = Path(__file__).parent.parent
URL = "https://github.com/someone/slimify"
FILES = [
    "scripts/release.py",
    "pyproject.toml",
    "CHANGELOG.md",
    "changes/README.md",
    "src/slimify/__init__.py",
    "docs/limits.md",
]


class Project:
    """A copy of the files that a release changes, with two changes to release."""

    def __init__(self, path: Path) -> None:
        """Copy the files into a new git repository."""
        self.path = path
        for name in FILES:
            (path / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / name, path / name)
        # Whatever has been released already doesn't matter here.
        intro, start, _ = self.read("CHANGELOG.md").partition(
            "release notes start -->\n"
        )
        self.write("CHANGELOG.md", intro + start)
        self.write("changes/7.added.md", "Add `slimify shrink`.\n")
        self.write("changes/+typo.fixed.md", "Fix a crash with \u00e9 in a name.\n")
        subprocess.run(["git", "init", "-q", str(path)], check=True)
        subprocess.run(["git", "-C", str(path), "add", "."], check=True)

    def read(self, name: str) -> str:
        """Return the text of a file."""
        return (self.path / name).read_text(encoding="utf-8")

    def write(self, name: str, text: str) -> None:
        """Change a file."""
        (self.path / name).write_text(text, encoding="utf-8", newline="\n")

    def files(self) -> dict[str, str]:
        """Return all files with their text."""
        paths = [path for path in self.path.rglob("*") if path.is_file()]
        names = [path.relative_to(self.path).as_posix() for path in paths]
        return {name: self.read(name) for name in names if ".git/" not in name}

    def run(self, *args: str) -> subprocess.CompletedProcess[str]:
        """Run the script of the copy."""
        command = [sys.executable, "-X", "utf8", "scripts/release.py", *args]
        return subprocess.run(
            command, cwd=self.path, capture_output=True, encoding="utf-8", check=False
        )


@pytest.fixture
def project(tmp_path: Path) -> Project:
    """Make a project to release."""
    return Project(tmp_path)


NOTES = """\
### Added

- Add `slimify shrink`. ([#7](https://github.com/valentincalomme/slimify/pull/7))

### Fixed

- Fix a crash with \u00e9 in a name.
"""


def test_a_release_moves_the_changes_to_the_changelog(project: Project) -> None:
    """The version, the changelog and the documentation change together."""
    result = project.run("prepare", "7.8.9")
    assert result.returncode == 0, result.stderr
    assert re.search(
        r"^## 7\.8\.9 \(\d{4}-\d\d-\d\d\)$", project.read("CHANGELOG.md"), re.M
    )
    assert '__version__ = "7.8.9"' in project.read("src/slimify/__init__.py")
    assert "valentincalomme/slimify@v7.8.9" in project.read("docs/limits.md")
    assert [path.name for path in (project.path / "changes").iterdir()] == ["README.md"]
    assert project.run("notes", "7.8.9").stdout == NOTES


def test_the_next_release_comes_first(project: Project) -> None:
    """Each version keeps its own notes."""
    project.run("prepare", "7.8.9")
    project.write("changes/8.changed.md", "Shrink more.\n")
    result = project.run("prepare", "7.9.0")
    assert result.returncode == 0, result.stderr
    changelog = project.read("CHANGELOG.md")
    assert changelog.index("## 7.9.0") < changelog.index("## 7.8.9")
    assert "Shrink more." in project.run("notes", "7.9.0").stdout
    assert project.run("notes", "7.8.9").stdout == NOTES


def test_a_trial_version_keeps_its_changes_for_later(project: Project) -> None:
    """They go to the changelog when the real version comes out."""
    before = project.files()
    assert project.run("prepare", "7.8.9rc0").returncode == 0
    after = project.files()
    changed = {name for name in after if after[name] != before.get(name)}
    assert changed == {"src/slimify/__init__.py"}
    assert project.run("notes", "7.8.9rc0").stdout == NOTES


@pytest.mark.parametrize("version", ["7.8", "v7.8.9", "7.8.9.dev0", "7.8.9-rc0"])
def test_a_wrong_version_changes_nothing(project: Project, version: str) -> None:
    """A version is written the way PyPI writes it."""
    before = project.files()
    result = project.run("prepare", version)
    assert result.returncode == 1
    assert "is not a version" in result.stderr
    assert project.files() == before


def test_a_version_is_released_once(project: Project) -> None:
    """PyPI never accepts a version twice."""
    project.run("prepare", "7.8.9")
    project.write("changes/8.changed.md", "Shrink more.\n")
    before = project.files()
    assert "already has 7.8.9" in project.run("prepare", "7.8.9").stderr
    assert project.files() == before


@pytest.mark.parametrize("version", ["7.8.9", "7.8.9rc0"])
def test_a_release_needs_changes(project: Project, version: str) -> None:
    """A release without changes for users is a mistake."""
    (project.path / "changes" / "7.added.md").unlink()
    (project.path / "changes" / "+typo.fixed.md").unlink()
    before = project.files()
    assert "no changes to release" in project.run("prepare", version).stderr
    assert project.files() == before


def test_a_change_with_a_wrong_name_is_an_error(project: Project) -> None:
    """Otherwise it would be missing from the changelog without a word."""
    project.write("changes/9.fix.md", "Fix it.\n")
    before = project.files()
    result = project.run("prepare", "7.8.9")
    assert result.returncode == 1
    assert "9.fix.md" in result.stderr
    assert project.files() == before


def test_a_released_version_needs_notes(project: Project) -> None:
    """The release notes on GitHub are never empty."""
    assert "says nothing about 9.9.9" in project.run("notes", "9.9.9").stderr


def test_bump_changes_only_the_version() -> None:
    """The rest of the module stays as it is."""
    source = '"""Doc."""\n\n__version__ = "0.1.0"\n'
    after = release.bump(source, "0.2.0rc0")
    assert after == '"""Doc."""\n\n__version__ = "0.2.0rc0"\n'
    assert release.current(after) == "0.2.0rc0"


def test_bump_refuses_a_module_without_a_version() -> None:
    """Otherwise the release would keep the old version."""
    with pytest.raises(release.ReleaseError, match="has no line"):
        release.bump("", "0.2.0")


@pytest.mark.parametrize("old", ["main", "v0.1.0"])
def test_pin_updates_the_action_and_the_hook(old: str) -> None:
    """People copy these examples, so they show the newest release."""
    page = f"- uses: valentincalomme/slimify@{old}\n    rev: {old}  # note\n"
    after = "- uses: valentincalomme/slimify@v0.2.0\n    rev: v0.2.0  # note\n"
    assert release.pin(page, "0.2.0") == after
    assert release.pin(page, "0.2.0rc0") == page


def test_the_documentation_has_both_examples() -> None:
    """If they move to another page, the script has to know."""
    assert len(release.PIN.findall(release.PINNED.read_text(encoding="utf-8"))) == 2


@pytest.mark.parametrize("version", ["0.1.0", "0.1.0rc0"])
def test_check_accepts_a_tag_that_fits(version: str) -> None:
    """No error means that the release can go on."""
    release.check(f"v{version}", version, URL, "someone/slimify")


@pytest.mark.parametrize(
    ("tag", "version", "repository", "message"),
    [
        ("v0.2.0", "0.1.0", "someone/slimify", "does not match"),
        ("v0.1.0.dev0", "0.1.0.dev0", "someone/slimify", "is not a version"),
        ("v0.1.0", "0.1.0", "someone/fork", "someone/fork"),
    ],
)
def test_check_refuses_a_tag_that_does_not_fit(
    tag: str, version: str, repository: str, message: str
) -> None:
    """Each mistake has a message that says what is wrong."""
    with pytest.raises(release.ReleaseError, match=message):
        release.check(tag, version, URL, repository)


@pytest.mark.parametrize("name", ["README.md", "CHANGELOG.md"])
def test_links_also_work_outside_the_repository(name: str) -> None:
    """PyPI shows the README and GitHub releases show the changelog."""
    text = (ROOT / name).read_text(encoding="utf-8")
    assert re.findall(r"\]\((?!https://)[^)]*\)", text) == []
