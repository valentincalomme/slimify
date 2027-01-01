"""Run the hook on a project, with prek."""

import random
import shutil
import sys
from pathlib import Path

import pytest

from tests.e2e.conftest import run

ROOT = Path(__file__).parents[2]
PROJECT = """\
[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[project]
name = "greetings"
version = "1.0"

[tool.slimify]
max-size = "10kB"
"""
CONFIG = """\
repos:
  - repo: "{repo}"
    rev: {revision}
    hooks:
      - id: slimify-check
        args: [--slim]
"""
LOCAL = ROOT / "tests" / "usage" / "automate" / "hook.yml"
ONLY_FOR_THE_SDIST = """
[tool.hatch.build.targets.sdist]
exclude = ["greetings/data.bin"]
"""


@pytest.mark.network
def test_hook_builds_and_checks_the_wheel(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, subtests: pytest.Subtests
) -> None:
    """A maintainer finds out that a wheel is too large before pushing it."""
    hooks, project = tmp_path / "hooks", tmp_path / "project"
    # A repository of its own, so that changes that are not committed count too.
    hooks.mkdir()
    for name in ("pyproject.toml", "README.md", "LICENSE", ".pre-commit-hooks.yaml"):
        shutil.copy(ROOT / name, hooks)
    shutil.copytree(
        ROOT / "src", hooks / "src", ignore=shutil.ignore_patterns("__pycache__")
    )
    package = project / "greetings"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("x = 1\n", encoding="utf-8")
    (project / "pyproject.toml").write_text(PROJECT, encoding="utf-8")
    for repository in (hooks, project):
        git = [
            "git",
            "-C",
            str(repository),
            "-c",
            "user.name=x",
            "-c",
            "user.email=x@x",
        ]
        run([*git, "init", "--quiet"])
        run([*git, "add", "."])
        run([*git, "commit", "--quiet", "--no-verify", "-m", "Start"])

    monkeypatch.chdir(project)
    hook = ["try-repo", str(hooks), "slimify-check", "--stage", "pre-push", "-v"]
    command: list[str | Path] = [sys.executable, "-m", "prek", *hook]
    home = str(tmp_path / "home")
    with subtests.test("a small and tidy package passes"):
        output = run(command, PREK_HOME=home)
        assert "greetings-1.0-" in output
        assert ": ok" in output

    (package / "data.bin").write_bytes(random.Random(0).randbytes(20_000))
    with subtests.test("a large package fails"):
        output = run(command, check=False, PREK_HOME=home)
        assert "over the limit of 10.0 kB" in output

    revision = run(["git", "-C", str(hooks), "rev-parse", "HEAD"]).strip()
    (project / ".pre-commit-config.yaml").write_text(
        CONFIG.format(repo=hooks.as_posix(), revision=revision), encoding="utf-8"
    )
    (project / ".config").mkdir()
    (project / ".config" / "slimify.toml").write_text(
        'max-size = "10kB"\nremove = ["greetings/data.bin"]\n', encoding="utf-8"
    )
    run(["git", "-C", str(project), "add", ".pre-commit-config.yaml"])
    with subtests.test("it can check what is left after slimming"):
        configured = [sys.executable, "-m", "prek", "run", "--stage", "pre-push", "-v"]
        output = run(configured, PREK_HOME=home)
        assert "after slimming): ok" in output
    shutil.rmtree(project / ".config")

    local = LOCAL.read_text(encoding="utf-8")
    assert "entry: uv run slimify check" in local
    # The project in the example has slimify installed, and here the tests have it.
    python = Path(sys.executable).as_posix()
    (project / ".pre-commit-config.yaml").write_text(
        local.replace("uv run slimify", f"{python} -m slimify"), encoding="utf-8"
    )
    run(["git", "-C", str(project), "add", ".pre-commit-config.yaml"])
    with subtests.test("it can use the slimify of the project"):
        output = run(configured, check=False, PREK_HOME=home)
        assert "over the limit of 10.0 kB" in output

    # The setting is only for the sdist, but a release builds the wheel from that.
    (project / "pyproject.toml").write_text(
        PROJECT + ONLY_FOR_THE_SDIST, encoding="utf-8"
    )
    # Prek sets changes aside that are not staged.
    run(["git", "-C", str(project), "add", "pyproject.toml"])
    with subtests.test("what a release leaves out does not count"):
        output = run(command, PREK_HOME=home)
        assert ": ok" in output
