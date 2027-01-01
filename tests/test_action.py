"""Tests for the script in action.yml, run as GitHub does.

The workflow `ci` uses the real action. These are about what it doesn't try, above all
what happens when something is wrong.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tests.demo import build_wheel, read_wheel

ROOT = Path(__file__).parent.parent
# Only installed with the tools for the documentation
yaml = pytest.importorskip("yaml")
pytestmark = pytest.mark.skipif(
    sys.platform == "win32" or not shutil.which("bash"), reason="needs bash"
)

NAME = "greetings-1.0-py3-none-any.whl"


def run_action(
    directory: Path, **inputs: str
) -> tuple[subprocess.CompletedProcess[str], str]:
    """Run the action in a directory, and return the result and the summary."""
    action = yaml.safe_load((ROOT / "action.yml").read_text(encoding="utf-8"))
    script = action["runs"]["steps"][-1]["run"]
    defaults = {name: value["default"] for name, value in action["inputs"].items()}
    values = defaults | inputs
    summary = directory / "summary.md"
    summary.touch()
    result = subprocess.run(
        ["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", script],
        cwd=directory,
        env={
            **os.environ,
            "PYTHON": sys.executable,
            "COMMAND": values["slimify-command"],
            "WHEELS": values["wheels"],
            "OUTPUT": values["output"],
            "VERIFY": values["verify"],
            "CONFIG": values["config"],
            "RUNNER_TEMP": str(directory),
            "GITHUB_STEP_SUMMARY": str(summary),
            "SLIMIFY_ACTION": str(ROOT),
        },
        capture_output=True,
        encoding="utf-8",
        check=False,
    )
    return result, summary.read_text(encoding="utf-8")


class TestWithoutOutput:
    """The action only checks, and changes nothing."""

    def test_fails_for_an_untidy_wheel(self, tmp_path: Path) -> None:
        """The summary shows what is in it, also when the step fails."""
        wheel = build_wheel(tmp_path / "dist")
        before = wheel.read_bytes()
        result, summary = run_action(tmp_path)
        assert result.returncode == 1, result.stderr
        assert "to remove" in result.stdout
        assert "| Made of |" in summary
        assert wheel.read_bytes() == before

    def test_uses_the_settings_in_config(self, tmp_path: Path) -> None:
        """The log starts with the settings, so that a wrong file is noticed."""
        build_wheel(tmp_path / "dist")
        (tmp_path / "ci.toml").write_text('keep = ["*"]\n', encoding="utf-8")
        result, _ = run_action(tmp_path, config="ci.toml")
        assert result.returncode == 0, result.stdout + result.stderr
        assert 'keep = ["*"]  # from ci.toml' in result.stdout


class TestWithOutput:
    """The smaller wheels appear there if everything is right."""

    def test_replaces_the_wheels(
        self, tmp_path: Path, subtests: pytest.Subtests
    ) -> None:
        """The output can be the directory that the wheels are in."""
        wheel = build_wheel(tmp_path / "dist")
        result, summary = run_action(tmp_path, output="dist")
        with subtests.test("the step succeeds"):
            assert result.returncode == 0, result.stdout + result.stderr
        with subtests.test("the tests are gone"):
            assert not [name for name in read_wheel(wheel) if "/tests/" in name]
        with subtests.test("the summary shows the difference"):
            assert "| Wheel | Before | After | Difference |" in summary
        with subtests.test("the log doesn't name a directory that is gone"):
            assert "Written to" not in result.stdout

    def test_gets_nothing_after_a_failure(self, tmp_path: Path) -> None:
        """Then a later step can't publish a wheel that is too large."""
        build_wheel(tmp_path / "dist")
        (tmp_path / "slimify.toml").write_text('max-size = "1B"\n', encoding="utf-8")
        result, _ = run_action(tmp_path, output="slimmed")
        assert result.returncode == 1, result.stderr
        assert not (tmp_path / "slimmed").exists()


def test_can_run_the_slimify_of_the_project(
    tmp_path: Path, subtests: pytest.Subtests
) -> None:
    """Then only the lock file of the project decides which version runs."""
    wheel = build_wheel(tmp_path / "dist")
    own, calls = tmp_path / "own.sh", tmp_path / "calls.txt"
    own.write_text(
        f'echo "$1 ${{PYTHONPATH-unset}}" >> "{calls}"\n'
        f'exec "{sys.executable}" -m slimify "$@"\n',
        encoding="utf-8",
    )
    result, _ = run_action(
        tmp_path, **{"slimify-command": "bash own.sh", "output": "dist"}
    )
    with subtests.test("the step succeeds"):
        assert result.returncode == 0, result.stdout + result.stderr
    with subtests.test("the wheel is smaller"):
        assert not [name for name in read_wheel(wheel) if "/tests/" in name]
    with subtests.test("the slimify of the action has no part in it"):
        commands = ["config", "slim", "inspect", "check"]
        called = calls.read_text(encoding="utf-8").splitlines()
        assert called == [f"{command} unset" for command in commands]


@pytest.mark.parametrize(
    ("inputs", "message"),
    [
        pytest.param({"verify": "true"}, "it needs output too", id="without output"),
        pytest.param({"verify": "yes"}, "has to be true or false", id="other value"),
    ],
)
def test_refuses_a_wrong_verify(
    tmp_path: Path, inputs: dict[str, str], message: str
) -> None:
    """Going on without comparing would look as if the wheels were compared."""
    result, summary = run_action(tmp_path, **inputs)
    assert result.returncode == 2
    assert "::error::verify" in result.stdout
    assert message in result.stdout
    assert summary == ""
