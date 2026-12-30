"""Tests for reading settings."""

from pathlib import Path

import pytest

from slimify.settings import (
    Settings,
    SettingsError,
    load_settings,
    parse_size,
)


def write(path: Path, text: str) -> Path:
    """Write a configuration file."""
    path.write_text(text, encoding="utf-8")
    return path


def test_defaults(tmp_path: Path) -> None:
    """Without settings, only files are removed."""
    settings = load_settings(directory=tmp_path, environ={})
    assert settings == Settings((), (), (), (), None)


@pytest.mark.parametrize(
    ("name", "header"),
    [("slimify.toml", ""), (".slimify.toml", ""), ("pyproject.toml", "[tool.slimify]")],
)
def test_reads_every_key_from_a_file(tmp_path: Path, name: str, header: str) -> None:
    """All files take the same keys."""
    write(
        tmp_path / name,
        f'{header}\ncomments = ["todos", "# region*"]\ndocstrings = "private:all"\n'
        'keep = ["a/*"]\n'
        'remove = ["b", "c"]\nmax-size = "1.5 MB"\n',
    )
    assert load_settings(directory=tmp_path, environ={}) == Settings(
        comments=("todos", "# region*"),
        docstrings=("private:all",),
        keep=("a/*",),
        remove=("b", "c"),
        max_size=1_500_000,
    )


def test_reads_every_key_from_the_environment(tmp_path: Path) -> None:
    """Lists are separated by commas."""
    environ = {
        "SLIMIFY_COMMENTS": "todos, # region*",
        "SLIMIFY_DOCSTRINGS": "sections,init-modules:all",
        "SLIMIFY_KEEP": "a/*, b",
        "SLIMIFY_REMOVE": "c",
        "SLIMIFY_MAX_SIZE": "500kB",
    }
    assert load_settings(directory=tmp_path, environ=environ) == Settings(
        comments=("todos", "# region*"),
        docstrings=("sections", "init-modules:all"),
        keep=("a/*", "b"),
        remove=("c",),
        max_size=500_000,
    )


def test_options_win_over_environment_over_file(tmp_path: Path) -> None:
    """Each source only replaces what it sets."""
    write(
        tmp_path / "slimify.toml",
        'comments = "todos"\ndocstrings = "all"\nkeep = ["a"]',
    )
    settings = load_settings(
        {"comments": "all"},
        directory=tmp_path,
        environ={"SLIMIFY_COMMENTS": "directives", "SLIMIFY_DOCSTRINGS": "none"},
    )
    assert settings == Settings(comments=("all",), docstrings=(), keep=("a",))


def test_uses_the_first_file_only(tmp_path: Path) -> None:
    """Files are not merged, and one without settings for slimify does not count."""
    write(tmp_path / "pyproject.toml", '[project]\nname = "x"\n')
    assert load_settings(directory=tmp_path, environ={}) == Settings()
    write(tmp_path / "pyproject.toml", '[tool.slimify]\nkeep = ["a"]\n')
    write(tmp_path / ".slimify.toml", 'comments = "all"\n')
    settings = load_settings(directory=tmp_path, environ={})
    assert settings == Settings(comments=("all",))


def test_config_replaces_the_search(tmp_path: Path) -> None:
    """The file can have any name."""
    write(tmp_path / "slimify.toml", 'comments = "all"')
    other = write(tmp_path / "other.toml", 'docstrings = "sections"')
    settings = load_settings(config=other, directory=tmp_path, environ={})
    assert settings == Settings(docstrings=("sections",))
    with pytest.raises(FileNotFoundError):
        load_settings(config=tmp_path / "missing.toml", environ={})


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ('coments = "all"', "unknown setting 'coments', use comments, docstrings"),
        ('comments = ["todo"]', "comments: 'todo' is not one of all, directives"),
        ('docstrings = "trim"', "docstrings: 'trim' is not one of all, details"),
        ('docstrings = "hidden:all"', "'hidden' is not one of modules, classes"),
        ('docstrings = "private"', "'private' is not one of all, details"),
        ("comments = 1", "comments: expected a list of strings, not 1"),
        ("max-size = []", "max-size: expected a size"),
        ('keep = "a"', "keep: expected a list of strings, not 'a'"),
        ("remove = [1]", "remove: expected a list"),
        ('max-size = "big"', "'big' is not a size"),
        ("max-size = true", "max-size: expected a size"),
        ("comments = ", "slimify.toml: "),
    ],
)
def test_explains_mistakes(tmp_path: Path, text: str, message: str) -> None:
    """A mistake never passes in silence, and the message says where it is."""
    write(tmp_path / "slimify.toml", text)
    with pytest.raises(SettingsError, match=r"slimify\.toml") as error:
        load_settings(directory=tmp_path, environ={})
    assert message in str(error.value)


def test_explains_a_table_that_is_not_one(tmp_path: Path) -> None:
    """Other tools have a single value in that place."""
    write(tmp_path / "pyproject.toml", "[tool]\nslimify = true\n")
    with pytest.raises(SettingsError, match=r"pyproject\.toml: tool\.slimify is not a"):
        load_settings(directory=tmp_path, environ={})


def test_explains_mistakes_in_options() -> None:
    """The message names the option."""
    with pytest.raises(SettingsError, match=r"^--comments: 'x' is not one of"):
        load_settings({"comments": "x"}, environ={})


def test_sizes_can_be_numbers(tmp_path: Path) -> None:
    """Then they are in bytes, and they can't be negative."""
    write(tmp_path / "slimify.toml", "max-size = 0\nmax-total-size = 2000")
    settings = load_settings(directory=tmp_path, environ={})
    assert settings == Settings(max_size=0, max_total_size=2000)
    write(tmp_path / "slimify.toml", "max-size = -1")
    with pytest.raises(SettingsError, match="expected a size, not -1"):
        load_settings(directory=tmp_path, environ={})


def test_explains_mistakes_in_the_environment(tmp_path: Path) -> None:
    """The message names the variable."""
    with pytest.raises(SettingsError, match="SLIMIFY_COMMENTS: 'x' is not one of"):
        load_settings(directory=tmp_path, environ={"SLIMIFY_COMMENTS": "x"})


@pytest.mark.parametrize("text", ["", "kB", "-1", "1 TB", "1,5 MB"])
def test_rejects_sizes(text: str) -> None:
    """Only decimal units are understood."""
    with pytest.raises(ValueError, match="is not a size"):
        parse_size(text)


class TestIndexUrl:
    """The address of a private index can hold a password, so it gets special care."""

    ADDRESS = "https://ann:s3cret@example.org/simple"

    def test_comes_from_a_file_without_a_password(self, tmp_path: Path) -> None:
        """A user name is fine, since pip needs it to find the password."""
        address = "https://ann@example.org/simple"
        write(tmp_path / ".slimify.toml", f'index-url = "{address}"')
        assert load_settings(directory=tmp_path, environ={}).index_url == address

    def test_environment_adds_the_password(self, tmp_path: Path) -> None:
        """The file has the address for everyone, and CI has one with the password."""
        write(tmp_path / ".slimify.toml", 'index-url = "https://example.org/simple"')
        environ = {"SLIMIFY_INDEX_URL": self.ADDRESS}
        settings = load_settings(directory=tmp_path, environ=environ)
        assert settings.index_url == self.ADDRESS

    def test_refuses_a_password_in_a_file(self, tmp_path: Path) -> None:
        """The file is usually committed. The message says where the password can go."""
        write(tmp_path / ".slimify.toml", f'index-url = "{self.ADDRESS}"')
        with pytest.raises(SettingsError, match="set SLIMIFY_INDEX_URL to") as error:
            load_settings(directory=tmp_path, environ={})
        assert "s3cret" not in str(error.value), "the message shows the password"

    def test_is_not_shown_with_the_other_settings(self) -> None:
        """Settings end up in logs and tracebacks."""
        assert "s3cret" not in repr(Settings(index_url=self.ADDRESS))

    @pytest.mark.parametrize(
        "value",
        [
            pytest.param("ann:s3cret@example.org/simple", id="no-scheme"),
            pytest.param("ftp://ann:s3cret@example.org", id="unknown-scheme"),
            pytest.param("https://ann:s3cret@[example", id="broken-address"),
            pytest.param(["https://ann:s3cret@example.org"], id="list"),
        ],
    )
    def test_refuses_what_is_not_an_address(self, value: object) -> None:
        """The value is not in the message, since it can hold a password."""
        with pytest.raises(SettingsError, match="--index-url: expected an") as error:
            load_settings({"index-url": value}, environ={})
        assert "s3cret" not in str(error.value), "the message shows the password"
