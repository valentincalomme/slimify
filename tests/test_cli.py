"""Tests for the command line interface."""

import contextlib
import json
import runpy
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from slimify import __version__
from slimify.badge import badge_json, badge_markdown
from slimify.cli import main
from tests.conftest import MakeWheel
from tests.demo import build_package, build_wheel

FILES = {
    "demo/__init__.py": "",
    **{f"demo/tests/test_{n:02}.py": "def test(): ..." for n in range(12)},
}


def test_lists_files_and_savings(
    make_wheel: MakeWheel, capsys: pytest.CaptureFixture[str]
) -> None:
    """The report shows the largest files and sums up the rest."""
    assert main(["inspect", str(make_wheel(FILES))]) == 0
    output = capsys.readouterr().out
    assert output.startswith("demo-1.0-py3-none-any.whl (")
    assert "Tests: 12 files" in output
    assert "demo/tests/test_09.py" in output
    assert "demo/tests/test_10.py" not in output
    assert "in 2 more (use --all to list them)" in output
    assert "Without 12 files, the wheel would be about" in output


def test_all_lists_every_file(
    make_wheel: MakeWheel, capsys: pytest.CaptureFixture[str]
) -> None:
    """With --all, nothing is summed up."""
    assert main(["inspect", "--all", str(make_wheel(FILES))]) == 0
    output = capsys.readouterr().out
    assert all(path in output for path in FILES if "tests" in path)
    assert "more" not in output


def test_clean_wheel(make_wheel: MakeWheel, capsys: pytest.CaptureFixture[str]) -> None:
    """A tidy wheel is reported as such."""
    assert main(["inspect", str(make_wheel({"demo/__init__.py": ""}))]) == 0
    assert "No unnecessary files found." in capsys.readouterr().out


def test_json(make_wheel: MakeWheel, capsys: pytest.CaptureFixture[str]) -> None:
    """The JSON report is complete."""
    wheel = make_wheel(FILES)
    assert main(["inspect", "--json", str(wheel)]) == 0
    [report] = json.loads(capsys.readouterr().out)
    assert report["wheel"] == str(wheel)
    assert report["size"] == wheel.stat().st_size
    assert report["savings"] == sum(file["savings"] for file in report["flagged"])
    assert len(report["flagged"]) == 12
    assert report["flagged"][0]["category"] == "tests"
    assert report["in_use"] == []


def test_bad_file_does_not_stop_the_others(
    make_wheel: MakeWheel, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Every readable wheel is still reported, and the exit code tells."""
    missing = tmp_path / "missing.whl"
    assert main(["inspect", str(missing), str(make_wheel(FILES))]) == 2
    captured = capsys.readouterr()
    assert "missing.whl: No such file or directory" in captured.err
    assert "Tests: 12 files" in captured.out


def test_control_characters_are_escaped(
    make_wheel: MakeWheel, capsys: pytest.CaptureFixture[str]
) -> None:
    """A file name in a wheel can't send commands to the terminal."""
    wheel = make_wheel({"demo/tests/\x1b[2J\u00e9.txt": ""})
    main(["inspect", str(wheel)])
    assert r"demo/tests/\x1b[2J\xe9.txt" in capsys.readouterr().out


@pytest.mark.parametrize("arguments", [[], ["nothing"]])
def test_needs_a_command(
    arguments: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    """The error starts with the name of the command, and names what is missing."""
    with pytest.raises(SystemExit) as error:
        main(arguments)
    assert error.value.code == 2
    message = capsys.readouterr().err
    assert message.startswith("usage: slimify [-h]")
    assert "command" in message.splitlines()[-1]


def test_version(capsys: pytest.CaptureFixture[str]) -> None:
    """Only the number, so that a script can use it."""
    with pytest.raises(SystemExit) as error:
        main(["--version"])
    assert error.value.code == 0
    assert capsys.readouterr().out == f"{__version__}\n"


def test_runs_as_a_module() -> None:
    """`python -m slimify` works."""
    command = [sys.executable, "-m", "slimify", "--version"]
    result = subprocess.run(command, capture_output=True, text=True, check=True)
    assert result.stdout.strip() == __version__


@pytest.fixture
def wheel(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    """Build the example wheel, and work in the directory that has `dist`."""
    monkeypatch.chdir(tmp_path)
    return str(build_wheel(Path("dist")))


@pytest.mark.usefixtures("wheel")
@pytest.mark.parametrize("options", [[], ["-o", "out", "--dry-run"]])
def test_slim_needs_one_destination(options: list[str]) -> None:
    """Nothing is replaced unless that was asked for."""
    with pytest.raises(SystemExit) as error:
        main(["slim", "dist/x.whl", *options])
    assert error.value.code == 2


def test_slim_does_not_replace_by_accident(
    wheel: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """Writing to the directory of the wheel needs --in-place."""
    before = Path(wheel).read_bytes()
    assert main(["slim", wheel, "-o", "dist/../dist"]) == 2
    assert "use --in-place" in capsys.readouterr().err
    assert Path(wheel).read_bytes() == before
    assert main(["slim", wheel, "--in-place"]) == 0
    assert len(Path(wheel).read_bytes()) < len(before)


def test_slim_json(wheel: str, capsys: pytest.CaptureFixture[str]) -> None:
    """The JSON report is complete."""
    assert main(["slim", wheel, "-o", "out", "--comments", "all", "--json"]) == 0
    [report] = json.loads(capsys.readouterr().out)
    assert Path(report["output"]).stat().st_size == report["new_size"]
    assert report["savings"] == report["size"] - report["new_size"] > 0
    assert len(report["removed"]) == 3
    assert [file["path"] for file in report["changed"]] == [
        "greetings/cli.py",
        "greetings/core.py",
    ]


def test_slim_reports_what_it_left_alone(capsys: pytest.CaptureFixture[str]) -> None:
    """Files that were skipped, and files that read docstrings."""
    with TemporaryDirectory() as directory:
        extra = {
            "greetings/old.py": "print 'hello'",
            "greetings/odd.py": "print(len.__doc__)",
        }
        wheel = str(build_wheel(Path(directory), extra))
        assert main(["slim", wheel, "--dry-run", "--docstrings", "all"]) == 0
    output = capsys.readouterr().out
    assert "greetings/old.py: this Python version can't parse it" in output
    assert "compare the wheels with verify:\n  greetings/odd.py" in output


def test_settings_come_from_the_project(
    wheel: str, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every command that has settings reads the file and the environment."""
    Path("slimify.toml").write_text('keep = ["greetings/tests"]', encoding="utf-8")
    assert main(["check", wheel]) == 0
    assert main(["check", wheel, "--keep", "nothing"]) == 1
    monkeypatch.setenv("SLIMIFY_MAX_SIZE", "1kB")
    assert main(["check", wheel]) == 1
    assert main(["check", wheel, "--max-size", "1MB"]) == 0
    Path("slimify.toml").write_text("keep = 1", encoding="utf-8")
    capsys.readouterr()
    assert main(["inspect", wheel]) == 2
    assert "slimify.toml: keep: expected a list" in capsys.readouterr().err


def test_missing_files_are_reported(
    wheel: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """No command shows a traceback for a wrong name."""
    for command in (
        ["slim", "no.whl", "--dry-run"],
        ["check", "no.whl"],
        ["verify", wheel, "no.whl"],
        ["badge", "no.whl"],
        ["inspect", wheel, "--config", "no.toml"],
    ):
        assert main(command) == 2
        error = capsys.readouterr().err
        assert error.startswith("slimify: no.")
        assert "No such file" in error


def test_verify_exit_codes(wheel: str, capsys: pytest.CaptureFixture[str]) -> None:
    """A difference fails, and so does a comparison of nothing."""
    broken = {"greetings/cli.py": "import not_there"}
    other = str(build_wheel(Path("other"), broken))
    assert main(["verify", wheel, wheel]) == 0
    assert main(["verify", wheel, other]) == 1
    output = capsys.readouterr().out
    assert "greetings.cli: ModuleNotFoundError" in output
    assert output.endswith("Compared 5 modules: 1 changed.\n")


def test_check_explains_what_takes_the_space(
    wheel: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """Only when the wheel is too large."""
    keep = ["--keep", "greetings/tests"]
    assert main(["check", wheel, *keep]) == 0
    assert "Made of" not in capsys.readouterr().out
    assert main(["check", wheel, *keep, "--max-size", "1kB"]) == 1
    output = capsys.readouterr().out
    assert "over the limit of 1.0 kB\n\nMade of:\n" in output
    assert "Largest files:" in output


def test_inspect_json_has_the_makeup(
    wheel: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """The parts add up to the wheel."""
    assert main(["inspect", wheel, "--json"]) == 0
    [report] = json.loads(capsys.readouterr().out)
    assert sum(part["size"] for part in report["parts"]) == report["size"]
    assert {"code", "comments", "docstrings", "tests"} <= {
        part["kind"] for part in report["parts"]
    }
    assert len(report["largest"]) == 5


def test_markdown_is_safe(capsys: pytest.CaptureFixture[str]) -> None:
    """The name of a file can't break the table or add a link."""
    with TemporaryDirectory() as directory:
        extra = {"greetings/a|b`[x](y).bin": bytes(range(256)) * 90}
        wheel = str(build_wheel(Path(directory), extra))
        assert main(["inspect", wheel, "--markdown"]) == 0
    assert r"| `greetings/a\|b'[x](y).bin` |" in capsys.readouterr().out


NEEDS_ONE = {
    "greetings/reader.py": "from greetings.core import greet as g\ng.__doc__[0]"
}


def test_diagnose(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """What is needed is grouped by what needs it, with a tip."""
    many = "\n".join(f'def f{n}():\n    """Text {n}."""' for n in range(2))
    reader = "from greetings import many\n[f(many) for f in [lambda m: 0]]\n"
    reader += "for n in range(2): getattr(many, f'f{n}').__doc__[0]"
    files = {"greetings/many.py": many, "greetings/reader.py": reader}
    wheel = build_wheel(tmp_path, files)
    assert main(["diagnose", str(wheel), "--docstrings", "all"]) == 0
    output = capsys.readouterr().out
    assert output.count("needs 2 docstrings:") == 1
    assert "Tip: allow for a missing docstring" in output

    arguments = ["diagnose", str(wheel), "--docstrings", "all", "--json"]
    assert main(arguments) == 0
    report = json.loads(capsys.readouterr().out)
    assert len(report["needs"]) == 2
    assert report["needs"][0]["kind"] == "docstring"
    assert report["needs"][0]["problem"]["path"] == "greetings/reader.py"


def test_diagnose_errors(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """The original is never replaced, and one wheel is looked at."""
    wheel = build_wheel(tmp_path, NEEDS_ONE)
    before = wheel.read_bytes()
    assert main(["diagnose", str(wheel), "-o", str(tmp_path)]) == 2
    assert "would replace" in capsys.readouterr().err
    assert wheel.read_bytes() == before
    (tmp_path / "other.whl").write_bytes(before)
    assert main(["diagnose", str(tmp_path / "*.whl")]) == 2
    assert "matches 2 files" in capsys.readouterr().err
    assert main(["diagnose", str(wheel), "--command", "exit 3"]) == 2
    assert "with the original wheel too" in capsys.readouterr().err


def test_diagnose_nothing(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Nothing is needed, so everything can go."""
    wheel = build_wheel(tmp_path, {"greetings/broken.py": "import not_installed"})
    assert main(["diagnose", str(wheel), "--comments", "all"]) == 0
    output = capsys.readouterr().out
    assert "Nothing breaks." in output
    assert "can't be imported here:\n  greetings.broken" in output


def test_inspect_dependencies(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The dependencies are in every kind of output, but only when asked for."""
    monkeypatch.setenv("PIP_NO_INDEX", "1")
    monkeypatch.setenv("PIP_FIND_LINKS", str(tmp_path))
    size = build_package(tmp_path, "other", 5000).stat().st_size
    wheel = str(build_package(tmp_path, "app", 10, ["other; extra == 'more'"]))

    assert main(["inspect", wheel, "--dependencies"]) == 0
    assert "No dependencies, for Python 3" in capsys.readouterr().out

    more = ["inspect", wheel, "--dependencies", "--extras", "more"]
    assert main(more) == 0
    assert "With 1 dependency, it is" in capsys.readouterr().out
    assert main([*more, "--markdown"]) == 0
    assert "| `other 1.0` | 5" in capsys.readouterr().out
    assert main([*more, "--json"]) == 0
    [report] = json.loads(capsys.readouterr().out)
    assert report["dependencies"]["size"] == size
    assert report["dependencies"]["packages"][0]["needed_by"] == ["app"]

    assert main(["inspect", wheel, "--json"]) == 0
    assert "dependencies" not in json.loads(capsys.readouterr().out)[0]
    assert main(["inspect", wheel, "--extras", "more"]) == 2
    assert "only makes sense with --dependencies" in capsys.readouterr().err
    assert main(["check", wheel, "--extras", "more"]) == 2
    assert "only makes sense with --max-total-size" in capsys.readouterr().err
    both = ["inspect", wheel, "--dependencies", "--extras", " more ,,other"]
    assert main(both) == 2
    assert "no extra called 'other'" in capsys.readouterr().err
    assert main(["inspect", wheel, "--dependencies", "--extras", "nope"]) == 2
    assert "no extra called 'nope'" in capsys.readouterr().err


def test_check_total(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The total has its own limit, and some dependencies can be left out."""
    monkeypatch.setenv("PIP_NO_INDEX", "1")
    monkeypatch.setenv("PIP_FIND_LINKS", str(tmp_path))
    monkeypatch.chdir(tmp_path)
    build_package(tmp_path, "large", 9000)
    build_package(tmp_path, "small", 10)
    requires = ["large", "small; extra == 'more'"]
    wheel = str(build_package(tmp_path, "app", 10, requires))
    check = ["check", wheel, "--max-total-size", "5kB"]

    assert main(check) == 1
    output = capsys.readouterr().out
    assert "over the total limit of 5.0 kB" in output
    assert "large 1.0, needed by app" in output

    left_out = [*check, "--exclude-dependencies", "large,typo", "--extras", "more"]
    assert main(left_out) == 0
    output = capsys.readouterr().out
    assert "with the dependencies that count): ok" in output
    assert "Not among the dependencies here: typo" in output

    settings = 'max-total-size = "1kB"\ninclude-dependencies = "small"\n'
    (tmp_path / "slimify.toml").write_text(settings)
    assert main(["check", wheel, "--extras", "more"]) == 1
    output = capsys.readouterr().out
    assert "Without the 1 that you don't count, it is" in output
    assert "large 1.0, needed by app (not counted)" in output

    (tmp_path / "slimify.toml").unlink()
    assert main(["check", wheel]) == 0
    assert "with dependencies" not in capsys.readouterr().out


def test_inspect_package(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A package is found by name, instead of by file."""
    monkeypatch.setenv("PIP_NO_INDEX", "1")
    monkeypatch.setenv("PIP_FIND_LINKS", str(tmp_path))
    wheel = str(build_package(tmp_path, "other", 10))
    assert main(["inspect", "--package", "other"]) == 0
    assert "other-1.0-py3-none-any.whl (" in capsys.readouterr().out
    assert main(["inspect", "--package", "nope"]) == 2
    assert "pip can't find" in capsys.readouterr().err
    assert main(["inspect", wheel, "--package", "other"]) == 2
    assert "or --package to download one" in capsys.readouterr().err


def test_badge(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """It compares two wheels, or finds out itself, and can go to a file."""
    wheel = str(build_wheel(tmp_path / "dist"))
    settings = ["--comments", "all"]
    assert main(["slim", wheel, "-o", str(tmp_path / "out"), *settings]) == 0
    slimmed = str(tmp_path / "out" / Path(wheel).name)
    capsys.readouterr()

    assert main(["badge", wheel, *settings]) == 0
    expected = capsys.readouterr().out
    size, new_size = (Path(path).stat().st_size for path in (wheel, slimmed))
    assert expected == f"{badge_markdown(size, new_size)}\n"
    assert main(["badge", wheel, slimmed]) == 0
    assert capsys.readouterr().out == expected

    file = tmp_path / "badge.json"
    assert main(["badge", wheel, slimmed, "--format", "json", "-o", str(file)]) == 0
    assert capsys.readouterr().out == ""
    assert file.read_text(encoding="utf-8") == f"{badge_json(size, new_size)}\n"


@pytest.mark.parametrize(("name", "runs"), [("__main__", 1), ("other", 0)])
def test_module_only_runs_as_a_script(
    name: str, runs: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Importing it does nothing, and the exit code is passed on."""
    calls: list[int] = []

    def fake() -> int:
        calls.append(1)
        return 3

    monkeypatch.setattr("slimify.cli.main", fake)
    with contextlib.suppress(SystemExit) if not runs else pytest.raises(SystemExit):
        runpy.run_module("slimify.__main__", run_name=name)
    assert len(calls) == runs
