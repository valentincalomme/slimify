"""Tests for what a release shows, and for the tools that prepare it."""

import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from slimify import __version__

ROOT = Path(__file__).parent.parent


def test_the_package_has_one_version() -> None:
    """PyPI shows the one in pyproject.toml, and `slimify --version` the other."""
    settings = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert settings["project"]["version"] == __version__, (
        "pyproject.toml and slimify/__init__.py name different versions, "
        "so change it with `just release` only"
    )


@pytest.mark.parametrize("name", ["README.md", "CHANGELOG.md"])
def test_links_also_work_outside_the_repository(name: str) -> None:
    """PyPI shows the README and GitHub releases show the changelog."""
    text = (ROOT / name).read_text(encoding="utf-8")
    relative = re.findall(r"\]\((?!https://)[^)]*\)", text)
    assert relative == [], f"{name} needs full links that start with https://"


@pytest.mark.skipif(
    sys.platform == "win32" or not shutil.which("just"), reason="needs just and bash"
)
def test_entries_get_the_number_of_their_pull_request(tmp_path: Path) -> None:
    """Nobody knows it while writing the entry, and the changelog links to it."""

    def run(*command: str) -> str:
        return subprocess.run(
            command, cwd=tmp_path, check=True, capture_output=True, encoding="utf-8"
        ).stdout

    def merge(title: str, *names: str) -> None:
        for name in names:
            (tmp_path / "changes" / name).write_text(title, encoding="utf-8")
        user = ["-c", "user.name=x", "-c", "user.email=x@x"]
        run("git", "add", ".")
        run("git", *user, "commit", "--no-verify", "-m", title)

    (tmp_path / "changes").mkdir()
    run("git", "init", "--quiet")
    merge("feat: add badges (#7)", "+a.added.md", "+b.added.md", "+c.fixed.md")
    merge("fix: mention #8 only", "+d.fixed.md")
    merge("docs: say it better (#9)", "+c.fixed.md", "5.added.md")
    just = ["just", "--justfile", str(ROOT / "justfile"), "--working-directory", "."]
    output = run(*just, "number-changes")

    found = {
        path.name: path.read_text(encoding="utf-8")
        for path in (tmp_path / "changes").iterdir()
    }
    assert found == {
        "7.added.md": "feat: add badges (#7)",
        "7.added.1.md": "feat: add badges (#7)",
        "7.fixed.md": "docs: say it better (#9)",
        "5.added.md": "docs: say it better (#9)",
        "+d.fixed.md": "fix: mention #8 only",
    }
    assert "+d.fixed.md gets no link" in output
