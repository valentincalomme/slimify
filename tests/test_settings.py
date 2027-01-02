"""Tests for reading settings."""

from pathlib import Path, PurePosixPath

import pytest

from slimify.settings import (
    Override,
    Settings,
    SettingsError,
    load_settings,
    parse_size,
)


def write(path: Path, text: str) -> Path:
    """Write a configuration file."""
    path.write_text(text, encoding="utf-8")
    return path


class TestSources:
    """Settings come from options, the environment or a file, in that order."""

    def test_nothing_is_set_by_default(self, tmp_path: Path) -> None:
        """Then only files are removed, and no code changes."""
        settings = load_settings(directory=tmp_path, environ={})
        assert settings == Settings(
            comments=(), docstrings=(), code=(), keep=(), remove=(), max_size=None
        )

    def test_none_is_remembered_for_code(self, tmp_path: Path) -> None:
        """Some kinds are automatic, so leaving it out is not the same as `none`."""
        for given, code in {
            "none": ("none",),
            "none,spaces": ("none", "spaces"),
            "spaces": ("spaces",),
        }.items():
            settings = load_settings({"code": given}, directory=tmp_path, environ={})
            assert settings.code == code, f"--code {given}"

    @pytest.mark.parametrize(
        ("name", "header"),
        [
            pytest.param(".slimify.toml", "", id=".slimify.toml"),
            pytest.param("slimify.toml", "", id="slimify.toml"),
            pytest.param("pyproject.toml", "[tool.slimify]", id="pyproject.toml"),
        ],
    )
    def test_every_file_takes_the_same_keys(
        self, tmp_path: Path, name: str, header: str
    ) -> None:
        """Only pyproject.toml needs a header, since other tools use it too."""
        write(
            tmp_path / name,
            f"""
            {header}
            comments = ["todos", "# region*"]
            docstrings = "private:all"
            keep = ["a/*"]
            remove = ["b", "c"]
            max-size = "1.5 MB"
            """,
        )
        assert load_settings(directory=tmp_path, environ={}) == Settings(
            comments=("todos", "# region*"),
            docstrings=("private:all",),
            keep=("a/*",),
            remove=("b", "c"),
            max_size=1_500_000,
        )

    def test_environment_takes_lists_with_commas(self, tmp_path: Path) -> None:
        """Each setting has a variable of its own."""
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

    def test_options_win_over_environment_over_file(self, tmp_path: Path) -> None:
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

    def test_only_the_first_file_counts(
        self, tmp_path: Path, subtests: pytest.Subtests
    ) -> None:
        """Files are not merged, so there is one place to look."""
        write(tmp_path / "pyproject.toml", '[project]\nname = "x"\n')
        with subtests.test("a pyproject.toml without settings for slimify"):
            assert load_settings(directory=tmp_path, environ={}) == Settings()
        write(tmp_path / "pyproject.toml", '[tool.slimify]\nkeep = ["a"]\n')
        write(tmp_path / "slimify.toml", 'comments = "all"\n')
        with subtests.test("a file for slimify comes before pyproject.toml"):
            settings = load_settings(directory=tmp_path, environ={})
            assert settings == Settings(comments=("all",))

    def test_files_are_found_in_the_order_of_mise(
        self, tmp_path: Path, subtests: pytest.Subtests
    ) -> None:
        """Who knows where mise looks, also knows where slimify does."""
        names = (
            ".slimify.toml",
            "slimify.toml",
            "slimify/config.toml",
            ".slimify/config.toml",
            ".config/slimify.toml",
            ".config/slimify/slimify.toml",
            ".config/slimify/config.toml",
        )
        for name in names:
            (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
            write(tmp_path / name, "keep = []")
        for name in names:
            with subtests.test(name):
                settings = load_settings(directory=tmp_path, environ={})
                assert settings.origins == {"keep": name}
            (tmp_path / name).unlink()

    def test_messages_say_which_file_it_is(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        subtests: pytest.Subtests,
    ) -> None:
        """Files in two directories can have the same name."""
        monkeypatch.chdir(tmp_path)
        folder = tmp_path / ".config"
        folder.mkdir()
        other = write(folder / "slimify.toml", "keep = []")
        relative = other.relative_to(tmp_path)
        for given, shown in {
            None: ".config/slimify.toml",
            relative: ".config/slimify.toml",
            # The rest of the path can hold the name of a user.
            other: "slimify.toml",
        }.items():
            with subtests.test("origin", config=str(given)):
                settings = load_settings(config=given, environ={})
                assert settings.origins == {"keep": shown}
        write(other, "kep = []")
        with (
            subtests.test("mistake"),
            pytest.raises(SettingsError, match=r"^\.config/slimify\.toml: unknown"),
        ):
            load_settings(environ={})

    def test_config_replaces_the_search(
        self, tmp_path: Path, subtests: pytest.Subtests
    ) -> None:
        """The file can have any name, but it has to exist."""
        write(tmp_path / "slimify.toml", 'comments = "all"')
        other = write(tmp_path / "other.toml", 'docstrings = "sections"')
        with subtests.test("another name"):
            settings = load_settings(config=other, directory=tmp_path, environ={})
            assert settings == Settings(docstrings=("sections",))
        with subtests.test("missing"), pytest.raises(FileNotFoundError):
            load_settings(config=tmp_path / "missing.toml", environ={})


class TestSizes:
    """A limit is a number of bytes, or text with a unit."""

    def test_numbers_are_bytes(self, tmp_path: Path) -> None:
        """Zero is a limit too, and not the same as no limit."""
        write(tmp_path / "slimify.toml", "max-size = 0\nmax-total-size = 2000")
        settings = load_settings(directory=tmp_path, environ={})
        assert settings == Settings(max_size=0, max_total_size=2000)

    def test_refuses_a_negative_number(self, tmp_path: Path) -> None:
        """No wheel would ever pass."""
        write(tmp_path / "slimify.toml", "max-size = -1")
        with pytest.raises(SettingsError, match="expected a size, not -1"):
            load_settings(directory=tmp_path, environ={})

    @pytest.mark.parametrize(
        "text",
        [
            pytest.param("", id="empty"),
            pytest.param("kB", id="no number"),
            pytest.param("-1", id="negative"),
            pytest.param("1 TB", id="unknown unit"),
            pytest.param("1,5 MB", id="decimal comma"),
        ],
    )
    def test_refuses_other_text(self, text: str) -> None:
        """Guessing could make a limit a thousand times too high."""
        with pytest.raises(ValueError, match="is not a size"):
            parse_size(text)


class TestMistakes:
    """A mistake never passes in silence, and the message says where it is."""

    @pytest.mark.parametrize(
        ("text", "message"),
        [
            pytest.param(
                'coments = "all"',
                "unknown setting 'coments', use comments, docstrings",
                id="unknown setting",
            ),
            pytest.param(
                'comments = ["todo"]',
                "comments: 'todo' is not one of all, directives",
                id="unknown kind of comment",
            ),
            pytest.param(
                'docstrings = "trim"',
                "docstrings: 'trim' is not one of all, details",
                id="unknown part of a docstring",
            ),
            pytest.param(
                'code = ["assert"]',
                "code: 'assert' is not one of asserts, debug-logs",
                id="unknown kind of code",
            ),
            pytest.param(
                'docstrings = "hidden:all"',
                "'hidden' is not one of modules, classes",
                id="unknown scope",
            ),
            pytest.param(
                'docstrings = "private"',
                "'private' is not one of all, details",
                id="scope without a part",
            ),
            pytest.param(
                "comments = 1",
                "comments: expected a list of strings, not 1",
                id="number instead of a list",
            ),
            pytest.param(
                'keep = "a"',
                "keep: expected a list of strings, not 'a'",
                id="text instead of a list",
            ),
            pytest.param(
                "remove = [1]", "remove: expected a list", id="list of numbers"
            ),
            pytest.param(
                "max-size = []", "max-size: expected a size", id="list as size"
            ),
            pytest.param('max-size = "big"', "'big' is not a size", id="word as size"),
            pytest.param(
                "max-size = true", "max-size: expected a size", id="true as size"
            ),
            pytest.param("comments = ", "slimify.toml: ", id="broken file"),
        ],
    )
    def test_in_a_file(self, tmp_path: Path, text: str, message: str) -> None:
        """The message names the file, the setting, and often what is possible."""
        write(tmp_path / "slimify.toml", text)
        with pytest.raises(SettingsError, match=r"slimify\.toml") as error:
            load_settings(directory=tmp_path, environ={})
        assert message in str(error.value)

    def test_in_pyproject(self, tmp_path: Path) -> None:
        """Other tools have a single value in that place."""
        write(tmp_path / "pyproject.toml", "[tool]\nslimify = true\n")
        with pytest.raises(
            SettingsError, match=r"pyproject\.toml: tool\.slimify is not a"
        ):
            load_settings(directory=tmp_path, environ={})

    def test_in_an_option(self) -> None:
        """The message names the option."""
        with pytest.raises(SettingsError, match=r"^--comments: 'x' is not one of"):
            load_settings({"comments": "x"}, environ={})

    def test_in_the_environment(self, tmp_path: Path) -> None:
        """The message names the variable."""
        with pytest.raises(SettingsError, match="SLIMIFY_COMMENTS: 'x' is not one of"):
            load_settings(directory=tmp_path, environ={"SLIMIFY_COMMENTS": "x"})


class TestOverrides:
    """Some files can have other settings than the rest."""

    PATH = PurePosixPath("demo/api/core.py")

    def test_come_from_a_file(self, tmp_path: Path) -> None:
        """What an override leaves out is different from what it sets to none."""
        write(
            tmp_path / "slimify.toml",
            """
            comments = "all"
            [[overrides]]
            files = "demo/a,b.py"
            comments = "none"
            [[overrides]]
            files = ["demo/_*", "demo/cli.py"]
            docstrings = ["sections", "private:all"]
            """,
        )
        settings = load_settings(directory=tmp_path, environ={})
        assert settings.overrides == (
            Override(files=("demo/a,b.py",), comments=()),
            Override(
                files=("demo/_*", "demo/cli.py"),
                docstrings=("sections", "private:all"),
            ),
        )

    @pytest.mark.parametrize(
        "pattern",
        [
            pytest.param("demo/api/core.py", id="path"),
            pytest.param("demo/api", id="directory"),
            pytest.param("*/core.py", id="glob"),
        ],
    )
    def test_replace_the_general_setting(self, pattern: str) -> None:
        """Only for files that match, and only the setting that is given."""
        override = Override(files=(pattern,), comments=("todos",))
        settings = Settings(("all",), ("sections",), overrides=(override,))
        assert settings.for_file(self.PATH) == Settings(("todos",), ("sections",))
        other = PurePosixPath("demo/other.py")
        assert settings.for_file(other) == Settings(("all",), ("sections",))

    def test_last_one_wins(self) -> None:
        """So a file can be an exception to an exception."""
        settings = Settings(
            overrides=(
                Override(files=("demo/*",), comments=("all",), docstrings=("all",)),
                Override(files=("demo/api",), comments=()),
            )
        )
        assert settings.for_file(self.PATH) == Settings(docstrings=("all",))

    def test_stay_when_an_option_replaces_the_general_setting(
        self, tmp_path: Path
    ) -> None:
        """Whoever tries another option still protects the files that need it."""
        write(
            tmp_path / "slimify.toml",
            '[[overrides]]\nfiles = "demo/api"\ncomments = "none"',
        )
        settings = load_settings({"comments": "all"}, directory=tmp_path, environ={})
        assert settings.comments == ("all",)
        assert settings.for_file(self.PATH).comments == ()

    @pytest.mark.parametrize(
        ("overrides", "message"),
        [
            pytest.param("1", "expected a list of tables, not 1", id="number"),
            pytest.param("['a']", "expected a list of tables", id="text"),
            pytest.param(
                "[{files = 'a', keep = 'b'}]",
                "number 1: unknown setting 'keep', use files, comments, docstrings",
                id="unknown-setting",
            ),
            pytest.param(
                "[{comments = 'all'}]", "number 1: it needs files", id="no-files"
            ),
            pytest.param(
                "[{files = 'a'}]",
                "number 1: it needs files, and one of comments, docstrings",
                id="no-settings",
            ),
            pytest.param(
                "[{files = [1], comments = 'all'}]",
                "number 1: files: expected a list of strings, not [1]",
                id="files-of-another-type",
            ),
            pytest.param(
                "[{files = 'a', comments = 'all'}, {files = 'a', docstrings = 'x'}]",
                "number 2: docstrings: 'x' is not one of all, details",
                id="unknown-part",
            ),
        ],
    )
    def test_explain_mistakes(
        self, tmp_path: Path, overrides: str, message: str
    ) -> None:
        """The message says which override is wrong."""
        write(tmp_path / "slimify.toml", f"overrides = {overrides}")
        with pytest.raises(
            SettingsError, match=r"^slimify\.toml: overrides: "
        ) as error:
            load_settings(directory=tmp_path, environ={})
        assert message in str(error.value)

    def test_refuse_unknown_kinds_from_python(self) -> None:
        """The same check as for the general settings."""
        with pytest.raises(SettingsError, match="'x' is not one of all, directives"):
            Override(files=("a",), comments=("x",))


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
