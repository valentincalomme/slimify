"""Tests for `slimify config`, which shows the settings that are in use."""

import tomllib
from pathlib import Path

import pytest

from slimify import __version__
from slimify._config import format_settings, hide_address
from slimify.settings import Override, Settings, load_settings
from tests.cli.conftest import Slimify


@pytest.fixture(autouse=True)
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Work in a directory with a settings file."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "slimify.toml").write_text(
        """
        comments = "directives"
        docstrings = "all"
        keep = ["demo/tests"]
        [[overrides]]
        files = "demo/api.py"
        docstrings = "none"
        """,
        encoding="utf-8",
    )
    return tmp_path


def lines(slimify: Slimify, *options: str) -> list[str]:
    """Return what the command prints."""
    result = slimify("config", *options)
    assert result.code == 0, result.err
    return result.out.splitlines()


class TestWhereSettingsComeFrom:
    """Nobody should have to guess which of the places wins."""

    def test_each_place_is_named(
        self,
        slimify: Slimify,
        monkeypatch: pytest.MonkeyPatch,
        subtests: pytest.Subtests,
    ) -> None:
        """The place is the one that wins, not each place that has the setting."""
        monkeypatch.setenv("SLIMIFY_DOCSTRINGS", "sections")
        monkeypatch.setenv("SLIMIFY_COMMENTS", "all")
        shown = lines(slimify, "--comments", "todos", "--max-size", "2 kB")
        for place, line in {
            "option": 'comments = ["todos"]  # from --comments, replaces ["all"] from '
            'SLIMIFY_COMMENTS and ["directives"] from slimify.toml',
            "variable": 'docstrings = ["sections"]  # from SLIMIFY_DOCSTRINGS, '
            'replaces ["all"] from slimify.toml',
            "file": 'keep = ["demo/tests"]  # from slimify.toml',
            "nowhere": "remove = []  # default",
            "option with a size": "max-size = 2000  # from --max-size",
            "nowhere, without a value": "# max-total-size is not set",
            "file, for some files": "[[overrides]]  # from slimify.toml",
        }.items():
            with subtests.test(place):
                assert line in shown

    def test_a_setting_that_was_emptied_is_not_a_default(
        self, slimify: Slimify
    ) -> None:
        """The value is the same, but someone chose it."""
        shown = lines(slimify, "--docstrings", "none")
        assert any(line.startswith("docstrings = []  # from --doc") for line in shown)

    def test_two_places_can_give_equal_settings(self) -> None:
        """Where a value comes from doesn't change what slimify does."""
        one = load_settings({"keep": ["a"]}, environ={}, directory="nowhere")
        other = load_settings(environ={"SLIMIFY_KEEP": "a"}, directory="nowhere")
        assert one == other
        assert one.origins != other.origins

    def test_settings_from_python_have_no_place(self) -> None:
        """Then nothing is claimed about the overrides either."""
        override = Override(files=("a",), comments=())
        assert format_settings(Settings(overrides=(override,))).endswith(
            '\n[[overrides]]\nfiles = ["a"]\ncomments = []'
        )


class TestWarnings:
    """Someone who cleans up the settings sees what can go."""

    def test_a_repeated_value(
        self,
        slimify: Slimify,
        monkeypatch: pytest.MonkeyPatch,
        subtests: pytest.Subtests,
    ) -> None:
        """Changing it in one place would have no effect, or only half of it."""
        monkeypatch.setenv("SLIMIFY_KEEP", "b,demo/tests")
        result = slimify("config", "--comments", "directives", "--keep", "demo/tests")
        with subtests.test("warning"):
            assert result.err == (
                "slimify: warning: comments: --comments repeats the value from "
                "slimify.toml, so one is not needed\n"
            )
        with subtests.test("line"):
            line = "# from --comments, replaces the same value from slimify.toml\n"
            assert line in result.out
        with subtests.test("a value that is needed to undo another"):
            assert 'replaces ["b", "demo/tests"] from SLIMIFY_KEEP' in result.out

    def test_order_makes_no_difference(
        self, slimify: Slimify, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The kinds in a list add up."""
        monkeypatch.setenv("SLIMIFY_CODE", "lines,spaces")
        assert "code: --code repeats" in slimify("config", "--code", "spaces,lines").err

    def test_a_file_that_is_not_used(
        self, project: Path, slimify: Slimify, subtests: pytest.Subtests
    ) -> None:
        """Only the first file counts, which is easy to forget."""
        warning = "slimify: warning: {} is not used, because another file comes first\n"
        other = project / "pyproject.toml"
        for content, name in {
            "[tool.slimify]": "with settings",
            "[project]": "without settings",
            "[": "with a mistake",
        }.items():
            other.write_text(content, encoding="utf-8")
            expected = warning.format(other.name) if name == "with settings" else ""
            with subtests.test(name):
                assert slimify("config").err == expected
        (project / ".config").mkdir()
        (project / ".config" / "slimify.toml").touch()
        with subtests.test("another place"):
            expected = warning.format(".config/slimify.toml")
            assert slimify("config").err == expected
        with subtests.test("a file that was chosen"):
            assert slimify("config", "--config", "slimify.toml").err == ""

    def test_other_commands_do_not_warn(self, wheel: Path, slimify: Slimify) -> None:
        """There, a repeated value does no harm."""
        Path("slimify.toml").write_text('comments = "all"', encoding="utf-8")
        assert slimify("slim", wheel, "--dry-run", "--comments", "all").err == ""


class TestReproducing:
    """Whoever gets the output can do the same as the one who sent it."""

    def test_output_is_a_settings_file(self, project: Path, slimify: Slimify) -> None:
        """Saved as a file, it gives the same settings, overrides included."""
        shown = lines(slimify, "--comments", "todos,# région*", "--max-size", "1MB")
        copy = project / "copy.toml"
        copy.write_text("\n".join(shown), encoding="utf-8")
        original = load_settings({"comments": "todos,# région*", "max-size": "1MB"})
        assert load_settings(config=copy) == original

    def test_names_the_versions(self, slimify: Slimify) -> None:
        """These can change the result too."""
        first = lines(slimify)[0]
        assert first.startswith(f"# slimify {__version__}, ")
        assert ", zlib " in first

    def test_a_mistake_is_still_an_error(self, project: Path, slimify: Slimify) -> None:
        """There are no settings to show, because no command would run."""
        (project / "slimify.toml").write_text('coments = "all"', encoding="utf-8")
        result = slimify("config")
        assert result.code == 2
        assert "unknown setting 'coments'" in result.err

    def test_the_name_of_a_file_can_not_add_settings(self) -> None:
        """A line break in it would end the comment."""
        settings = Settings(keep=("a",), origins={"keep": 'x\nremove = ["*"]'})
        assert tomllib.loads(format_settings(settings))["remove"] == []


class TestPublicPlaces:
    """People paste the output in an issue that everyone can read."""

    @pytest.mark.parametrize(
        ("address", "shown"),
        [
            pytest.param(
                "https://example.org:8080/simple",
                "https://example.org:8080/****",
                id="without a password",
            ),
            pytest.param(
                "https://ann:s3cret@example.org/simple",
                "https://example.org/****",
                id="password",
            ),
            pytest.param(
                "https://example.org/s3cret/simple",
                "https://example.org/****",
                id="token in the path",
            ),
            pytest.param(
                "https://example.org/simple?token=s3cret",
                "https://example.org/****",
                id="token in the query",
            ),
            pytest.param(
                "https://ann:s3cret/x@example.org/simple",
                "https://****/****",
                id="password with a slash",
            ),
            pytest.param(
                "https://ann:s3cret@x@example.org/simple",
                "https://****/****",
                id="password with an at sign",
            ),
            pytest.param("file:///home/ann/s3cret", "file:///****", id="directory"),
        ],
    )
    def test_only_the_server_of_an_index_is_shown(
        self, address: str, shown: str
    ) -> None:
        """Without a clear server, nothing is."""
        assert hide_address(address) == shown

    def test_the_command_hides_the_address(
        self, slimify: Slimify, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The line still says that there is an index, and who set it."""
        address = "https://ann:s3cret@example.org/simple"
        monkeypatch.setenv("SLIMIFY_INDEX_URL", address)
        line = 'index-url = "https://example.org/****"  # from SLIMIFY_INDEX_URL'
        assert line in lines(slimify)

    def test_the_command_hides_addresses_that_lost(
        self, slimify: Slimify, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The one that is not used can still have a password that works."""
        monkeypatch.setenv("SLIMIFY_INDEX_URL", "https://ann:s3cret@a.org/simple")
        shown = "\n".join(lines(slimify, "--index-url", "https://b.org/simple"))
        assert "s3cret" not in shown, "the output shows the password"
        assert 'replaces "https://a.org/****" from SLIMIFY_INDEX_URL' in shown

    def test_addresses_in_other_settings_lose_their_password(
        self, slimify: Slimify
    ) -> None:
        """A pattern for comments can hold one."""
        shown = "\n".join(lines(slimify, "--comments", "# https://ann:s3cret@a.org*"))
        assert "s3cret" not in shown, "the output shows the password"
        assert "@a.org*" in shown, "too much is hidden"
