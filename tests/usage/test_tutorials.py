"""Follow the tutorials, and use the settings of the page about choosing them."""

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from slimify.inspection import inspect_wheel
from slimify.settings import load_settings
from slimify.slimming import slim_wheel
from slimify.verification import verify_wheel
from tests.usage.files import prepare
from tests.usage.test_examples import DOCS, check, run

HERE = Path(__file__).parent
TUTORIAL = HERE / "tutorial"
FILES = {
    "pyproject.toml": "pyproject.toml",
    "init.txt": "src/recipes/__init__.py",
    "scaling.txt": "src/recipes/scaling.py",
    "test_scaling.txt": "src/recipes/tests/test_scaling.py",
}


@pytest.mark.network
def test_first_tutorial(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    subtests: pytest.Subtests,
) -> None:
    """Every step prints what the page shows, in the order of the page."""
    # In CI, uv runs the tests, so this is never skipped there.
    uv = os.environ.get("UV") or shutil.which("uv")
    if uv is None:
        pytest.skip("the tutorial builds with uv")
    page = (DOCS / "start" / "first-wheel.md").read_text(encoding="utf-8")
    for name, place in FILES.items():
        assert f'title="{place}"\n--8<-- "tests/usage/tutorial/{name}"' in page, (
            f"the page doesn't show {name} as {place}"
        )
        path = tmp_path / place
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(TUTORIAL / name, path)
    monkeypatch.chdir(tmp_path)

    # This downloads the build backend.
    assert "\nuv build --wheel\n" in page, "the page builds in another way"
    subprocess.run([uv, "build", "--wheel"], check=True, capture_output=True)

    for step in re.findall(r'"tests/usage/tutorial/(\w+)\.console"', page):
        example = TUTORIAL / f"{step}.console"
        text = example.read_text(encoding="utf-8")
        if step == "settings":
            with (tmp_path / "pyproject.toml").open("a", encoding="utf-8") as file:
                file.write((TUTORIAL / "settings.toml").read_text(encoding="utf-8"))
        actual = ""
        with subtests.test(step):
            actual = check(text, capsys)
        if actual and "UPDATE_EXAMPLES" in os.environ:
            example.write_text(actual, encoding="utf-8", newline="\n")


@pytest.mark.parametrize("name", ["ci", "release"])
def test_workflow_uses_the_small_wheel(
    name: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The later steps upload what is in `dist`, so that has to be the small one."""
    prepare(tmp_path)
    monkeypatch.chdir(tmp_path)
    (tmp_path / "dist").rename("built")
    text = (HERE / "automate" / f"{name}.yml").read_text(encoding="utf-8")
    slimify = r"run: uv.* slimify(?:==\S+)? ((?:slim|verify) .+)"
    commands = re.findall(slimify, text)
    assert len(commands) == 2, "the workflow should slim the wheel and verify it"
    for command in commands:
        # The shell fills in the patterns.
        words = [
            str(next(tmp_path.glob(word)).relative_to(tmp_path))
            if "*" in word
            else word
            for word in command.split()
        ]
        output = run(" ".join(["slimify", *words]).replace("\\", "/"), capsys)
    assert "no differences" in output, "the last step should be verify"
    assert "ok" in run("slimify check dist/*.whl", capsys), "`dist` has the large wheel"


@pytest.mark.parametrize("name", ["tool", "library", "testing"])
def test_package_still_works_with_a_profile(name: str, tmp_path: Path) -> None:
    """The settings on the page are safe for a package such as the example."""
    prepare(tmp_path)
    shutil.copy(HERE / "profiles" / f"{name}.toml", tmp_path / "pyproject.toml")
    settings = load_settings(directory=tmp_path, environ={})
    [wheel] = (tmp_path / "dist").glob("*.whl")
    report = slim_wheel(wheel, tmp_path / "slimmed", settings)
    assert report.output is not None, "no wheel was written"
    assert verify_wheel(wheel, report.output).differences == ()
    if name == "testing":
        assert inspect_wheel(wheel, settings).flagged == (), "it should keep the tests"
    if name == "tool":
        assert report.changed, "it should remove more than files"
