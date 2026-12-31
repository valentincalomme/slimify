"""Tests for the log, which shows why something went wrong."""

import logging
import subprocess
import sys
from pathlib import Path

import pytest

from slimify import cli
from slimify._log import redact, run
from slimify.cli import main
from tests.demo import build_package, build_wheel

HINT = "Add --verbose to see what slimify did."
PYTHON = subprocess.list2cmdline([sys.executable])


@pytest.fixture(autouse=True)
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Work in an empty directory, where pip finds nothing."""
    monkeypatch.delenv("SLIMIFY_VERBOSE", raising=False)
    monkeypatch.setenv("PIP_NO_INDEX", "1")
    monkeypatch.setenv("PIP_CONFIG_FILE", str(tmp_path / "none"))
    monkeypatch.chdir(tmp_path)
    return tmp_path


class TestPasswordsStayHidden:
    """A log gets pasted into public issues, so no password can be in it."""

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            pytest.param(
                "https://me:secret@host/simple/", "https://****@host/simple/", id="user"
            ),
            pytest.param("https://secret@host/", "https://****@host/", id="token"),
            pytest.param("https://me:se/cr@et@host/", "https://****@host/", id="raw"),
            pytest.param(
                "git+ssh://me:secret@host/x", "git+ssh://****@host/x", id="git"
            ),
            pytest.param("'me:secret@host/x'", "'****@host/x'", id="no scheme"),
            pytest.param(
                "'https://host/a.whl?sig=secret#sha256=1'",
                "'https://host/a.whl?****#sha256=1'",
                id="query",
            ),
            pytest.param(
                "https://a:secret@x/ and https://b:secret@y/",
                "https://****@x/ and https://****@y/",
                id="two addresses",
            ),
        ],
    )
    def test_in_an_address(self, text: str, expected: str) -> None:
        """Only the part that can be secret goes, so the rest still helps."""
        assert redact(text) == expected

    @pytest.mark.parametrize(
        "text",
        ["https://host/simple/", "http://host:8080/a", "me@host", "file:///a/b", "a?b"],
    )
    def test_other_text_is_not_changed(self, text: str) -> None:
        """An address without a password is worth reading."""
        assert redact(text) == text

    def test_in_arguments_and_settings(
        self, project: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Both are in the log, whatever they are."""
        wheel = str(build_wheel(project))
        main(["inspect", wheel, "--keep", "https://me:secret@host/", "-v"])
        log = capsys.readouterr().err
        assert "--keep is ['https://****@host/']" in log
        assert "secret" not in log, "the log shows a password"

    def test_in_the_command_and_output_of_a_program(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        """The log leaves it out, but slimify gets the output as it is."""
        caplog.set_level(logging.DEBUG, "slimify")
        code = "import sys; print(sys.argv[1]); sys.exit(3)"
        address = "https://me:secret@host/"
        assert run([sys.executable, "-c", code, address]) == (3, address)
        assert "exit code 3" in caplog.text
        assert "https://****@host/" in caplog.text
        assert "secret" not in caplog.text, "the log shows a password"

    def test_in_an_error(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Without --verbose, errors are safe to share too."""

        def fail(*_: object) -> None:
            raise OSError(1, "no answer from https://me:secret@host/")

        monkeypatch.setattr(cli, "load_settings", lambda *_, **__: fail())
        assert main(["inspect", "x.whl"]) == 2
        error = capsys.readouterr().err
        assert error == "slimify: no answer from https://****@host/\n"


class TestWhenTheLogIsShown:
    """It is there for who asks, and out of the way for everyone else."""

    @pytest.mark.parametrize("value", [None, "", "0", "false", "False"])
    def test_not_by_default(
        self,
        value: str | None,
        project: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """A success prints the report and nothing else."""
        if value is not None:
            monkeypatch.setenv("SLIMIFY_VERBOSE", value)
        assert main(["inspect", str(build_wheel(project))]) == 0
        assert capsys.readouterr().err == ""

    def test_with_the_option_or_the_variable(
        self,
        project: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Both show it on stderr, so that a script can still read the report."""
        wheel = str(build_wheel(project))
        main(["inspect", wheel, "--json"])
        report = capsys.readouterr().out
        main(["inspect", wheel, "--json", "--verbose"])
        option = capsys.readouterr()
        monkeypatch.setenv("SLIMIFY_VERBOSE", "1")
        main(["inspect", wheel, "--json"])
        variable = capsys.readouterr()
        assert option.out == variable.out == report
        for log in (option.err, variable.err):
            assert "slimify " in log
            assert f"opening {wheel}" in log

    def test_stops_after_the_command(self, project: Path) -> None:
        """Python code that calls `main` keeps its own way of logging."""
        logger = logging.getLogger("slimify")
        before = (logger.level, list(logger.handlers))
        main(["inspect", str(build_wheel(project)), "--verbose"])
        assert (logger.level, logger.handlers) == before


class TestWhatTheLogExplains:
    """Each kind of failure or surprise leaves a trace of its cause."""

    def test_where_settings_come_from(
        self,
        project: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """The last one wins, so every place is listed in that order."""
        wheel = str(build_wheel(project))
        main(["check", wheel, "-v"])
        assert "no settings in .slimify.toml, slimify.toml" in capsys.readouterr().err

        (project / "slimify.toml").write_text('max-size = "1kB"', encoding="utf-8")
        monkeypatch.setenv("SLIMIFY_MAX_SIZE", "2kB")
        main(["check", wheel, "--max-size", "3kB", "-v"])
        log = capsys.readouterr().err
        places = [
            f"reading settings from {(project / 'slimify.toml').resolve()}",
            "slimify.toml: max-size is '1kB'",
            "SLIMIFY_MAX_SIZE is '2kB'",
            "--max-size is '3kB'",
        ]
        found = [log.find(place) for place in places]
        assert -1 not in found, f"something of {places} is missing in:\n{log}"
        assert found == sorted(found), "the places are not in the order that counts"

    def test_why_a_file_stays(
        self, project: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """An import, a name in a string, or a module that can't be read."""
        files = {
            "greetings/a.py": "import greetings.tests.test_core\nopen('NOTES.md')",
            "greetings/old.py": "print 'hello'",
            "greetings/docs/NOTES.md": "",
        }
        main(["inspect", str(build_wheel(project, files)), "-v"])
        log = capsys.readouterr().err
        imported = "greetings/tests/test_core.py stays, because greetings/a.py imports"
        assert imported in log
        assert "greetings/docs/NOTES.md stays, because the package seems to" in log
        assert "greetings/old.py can't be parsed" in log

    def test_what_slim_did(
        self, project: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """A module that is left alone, and what was written."""
        wheel = str(build_wheel(project, {"greetings/old.py": "print 'hello'"}))
        main(["slim", wheel, "-o", "out", "--comments", "all", "-v"])
        log = capsys.readouterr().err
        assert "greetings/old.py stays as it is" in log
        assert "wrote out" in log

    def test_what_pip_said(
        self, project: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Including where it looked, which it only says when it isn't quiet."""
        wheel = str(build_package(project, "app", 10, ["other"]))
        index = project / "index"
        build_package(index, "other", 10)
        arguments = ["inspect", wheel, "--dependencies", "-v"]
        assert main(arguments) == 2
        log = capsys.readouterr().err
        assert "running: " in log
        assert "--quiet" not in log

        with pytest.MonkeyPatch.context() as patch:
            patch.setenv("PIP_FIND_LINKS", str(index))
            assert main(arguments) == 0
        assert "pip chose other 1.0 from file:" in capsys.readouterr().err

    def test_why_a_module_can_not_be_imported(
        self, project: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """The report only names the module, and the log has the traceback."""
        wheel = str(build_wheel(project, {"greetings/a.py": "import not_installed"}))
        main(["verify", wheel, wheel, "-v"])
        log = capsys.readouterr().err
        assert "ModuleNotFoundError: No module named 'not_installed'" in log
        assert "the imports ended with exit code 0" in log

    def test_what_diagnose_tried(
        self, project: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Each step of the search, and each run of the command."""
        reader = "from greetings.core import greet as g\ng.__doc__[0]"
        wheel = str(build_wheel(project, {"greetings/reader.py": reader}))
        command = f'{PYTHON} -c "import greetings.core"'
        main(["diagnose", wheel, "--docstrings", "all", "--command", command, "-v"])
        log = capsys.readouterr().err
        assert "trying without" in log
        assert "needed: Item(path='greetings/core.py'" in log
        assert f"running: {command}" in log


class TestHowErrorsLook:
    """An error says what to do next, and can't do anything else."""

    @pytest.mark.parametrize(
        "arguments",
        [
            pytest.param(["inspect", "--package", "nope"], id="package"),
            pytest.param(["inspect", "app.whl", "--dependencies"], id="dependencies"),
            pytest.param(["verify", "broken.whl", "broken.whl"], id="verify"),
        ],
    )
    def test_names_the_option_where_the_log_helps(
        self, arguments: list[str], project: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Something outside slimify failed, so there is more to know."""
        build_package(project, "app", 10, ["other"]).rename("app.whl")
        modules = {
            f"greetings/{name}.py": "0/0" for name in ("__init__", "core", "cli")
        }
        build_wheel(project, modules).rename("broken.whl")
        assert main(arguments) == 2
        assert capsys.readouterr().err.splitlines()[-1] == HINT
        assert main([*arguments, "--verbose"]) == 2
        assert HINT not in capsys.readouterr().err

    def test_is_silent_about_it_where_the_message_is_enough(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """A typing mistake needs no investigation."""
        assert main(["inspect", "x.whl", "--config", "no.toml"]) == 2
        assert HINT not in capsys.readouterr().err

    def test_lines_stay_apart_and_harmless(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Output of others can't send commands to a terminal or to GitHub Actions."""

        def fail(*_: object) -> None:
            raise OSError(1, "one\n::error::two\n\x1b[2Jthree")

        monkeypatch.setattr(cli, "load_settings", lambda *_, **__: fail())
        main(["inspect", "x.whl"])
        assert capsys.readouterr().err.splitlines() == [
            "slimify: one",
            "  | ::error::two",
            r"  | \x1b[2Jthree",
        ]

    def test_a_bug_in_slimify(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """It doesn't look like a wheel that fails a check, which is exit code 1."""

        def crash(*_: object) -> None:
            msg = "no such key"
            raise KeyError(msg)

        monkeypatch.setattr(cli, "load_settings", lambda *_, **__: crash())
        assert main(["check", "x.whl"]) == 2
        error = capsys.readouterr().err
        assert "Traceback" in error
        assert "in crash" in error
        assert "slimify: unexpected KeyError, which is a bug in slimify" in error
