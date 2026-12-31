"""Tests for finding the comments that a wheel still holds."""

from pathlib import Path

import pytest

from slimify._source import CannotSlimError, find_comments, slim_source
from slimify.cli import main
from slimify.comments import Comment
from slimify.comments import find_comments as find_in_wheel
from slimify.settings import Override, Settings, SettingsError
from slimify.slimming import slim_wheel
from tests.demo import CORE, build_wheel

MODULE = "greetings/extra.py"


class TestInAModule:
    """Which comments count, for each kind that someone can forbid."""

    @pytest.mark.parametrize(
        ("kinds", "expected"),
        [
            pytest.param(
                ["all"],
                {3: "# TODO: in the notice", 5: "# why  # noqa", 6: "# FIXME later"},
                id="all",
            ),
            pytest.param(
                ["todos"], {3: "# TODO: in the notice", 6: "# FIXME later"}, id="todos"
            ),
            pytest.param(["directives"], {5: "# noqa"}, id="directives"),
            pytest.param(["# why*"], {5: "# why  # noqa"}, id="pattern"),
        ],
    )
    def test_finds_the_forbidden_kinds(
        self, kinds: list[str], expected: dict[int, str]
    ) -> None:
        """The notice and the first line are fine, a TODO in the notice is not."""
        source = (
            "#!/usr/bin/env python\n# Copyright Ada\n# TODO: in the notice\n\n"
            "import a  # why  # noqa\nx = '# text'  # FIXME later\n"
        )
        found = find_comments(source.encode(), kinds)
        assert found == expected, f"wrong comments for {kinds}"

    @pytest.mark.parametrize(
        "source",
        [
            pytest.param("x = 1  # slimify: keep, ask Bob", id="kept-comment"),
            pytest.param("# slimify: skip-file\nx = 1  # one", id="skipped-file"),
            pytest.param("# slimify: keep-comments\nx = 1  # one", id="kept-module"),
            pytest.param("# coding: utf-8\nx = 1", id="encoding"),
        ],
    )
    def test_accepts_what_has_to_stay(self, source: str) -> None:
        """Nobody can fix these without giving up what they asked for."""
        assert find_comments(source.encode(), ["all"]) == {}, "it should be accepted"

    @pytest.mark.parametrize(
        "source",
        [
            pytest.param(b"print 'x'  # one", id="old-syntax"),
            pytest.param(b"x = 1\ry = 2  # one", id="old-mac-line-endings"),
        ],
    )
    def test_refuses_to_guess(self, source: bytes) -> None:
        """An empty answer would mean that there are no comments."""
        with pytest.raises(CannotSlimError):
            find_comments(source, ["all"])

    def test_reports_what_can_be_parsed_but_not_divided(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The two parsers of Python don't always agree."""

        def fail(_: str) -> None:
            msg = "odd"
            raise SyntaxError(msg)

        monkeypatch.setattr("slimify._module._find_comments", fail)
        with pytest.raises(CannotSlimError, match="can't be read: odd"):
            find_comments(b"x = 1", ["all"])

    @pytest.mark.parametrize("kind", ["all", "todos", "directives", "# always*"])
    def test_slimming_solves_it(self, kind: str) -> None:
        """What `comments` removes, `forbid-comments` no longer finds."""
        source = f"{CORE}\nx = 1  # noqa\n# TODO: more\n#   and more\n".encode()
        assert find_comments(source, [kind]), "the example has nothing to find"
        slimmed = slim_source(source, Settings(comments=(kind,)))
        assert find_comments(slimmed, [kind]) == {}, "slimming left some behind"


class TestInAWheel:
    """Which files count."""

    def test_type_stubs_count_but_tests_do_not(self, tmp_path: Path) -> None:
        """Unnecessary files have to go as a whole, so their comments don't matter."""
        wheel = build_wheel(
            tmp_path,
            {
                "greetings/extra.pyi": "x: int  # TODO: stub",
                "greetings/tests/test_more.py": "# TODO: test\ndef test(): ...",
                "greetings/extra.js": "# TODO: not Python",
            },
        )
        report = find_in_wheel(wheel, Settings(forbid_comments=("todos",)))
        assert report.comments == (Comment("greetings/extra.pyi", 1, "# TODO: stub"),)
        assert report.unreadable == ()

    def test_slimmed_wheel_passes(self, tmp_path: Path) -> None:
        """With the same kinds, slimming leaves nothing that the check refuses."""
        files = {
            MODULE: "# Copyright me\n# TODO: fix the licence\nx = 1\n",
            "greetings/extra.pyi": "# TODO: internal\nx: int  # type: ignore\n",
        }
        wheel = build_wheel(tmp_path, files)
        settings = Settings(comments=("all",), forbid_comments=("all",))
        paths = {comment.path for comment in find_in_wheel(wheel, settings).comments}
        assert files.keys() <= paths, "the example has nothing to find"
        slimmed = slim_wheel(wheel, tmp_path / "slimmed", settings).output
        assert slimmed is not None
        assert find_in_wheel(slimmed, settings).comments == ()

    def test_broken_stub_is_left_alone_and_reported(self, tmp_path: Path) -> None:
        """This only matters to those who remove comments."""
        path = "greetings/extra.pyi"
        wheel = build_wheel(tmp_path, {path: "x: # TODO: ask Bob"})
        report = slim_wheel(wheel, None, Settings(comments=("all",)))
        assert [file.path for file in report.skipped] == [path]
        report = slim_wheel(wheel, None, Settings(docstrings=("all",)))
        assert report.skipped == (), "nothing had to go from the stub"

    def test_looks_for_all_comments_by_default(self, tmp_path: Path) -> None:
        """Whoever calls it from Python without settings wants to see everything."""
        assert len(find_in_wheel(build_wheel(tmp_path)).comments) == 4

    def test_overrides_decide_for_their_files(self, tmp_path: Path) -> None:
        """A module can be allowed to hold comments, or be the only one that isn't."""
        files = {MODULE: "x = 1  # one", "greetings/other.py": "y = 2  # two"}
        wheel = build_wheel(tmp_path, files)

        allow = Override(files=(MODULE,), forbid_comments=())
        settings = Settings(forbid_comments=("all",), overrides=(allow,))
        paths = {comment.path for comment in find_in_wheel(wheel, settings).comments}
        assert "greetings/other.py" in paths, "the general setting should still count"
        assert MODULE not in paths, "the override should allow this comment"

        forbid = Override(files=(MODULE,), forbid_comments=("all",))
        settings = Settings(overrides=(forbid,))
        assert settings.forbids_comments, "check would not look for comments"
        found = find_in_wheel(wheel, settings).comments
        assert found == (Comment(MODULE, 1, "# one"),)

    def test_kept_files_are_accepted(self, tmp_path: Path) -> None:
        """Their owner chose to share them as they are."""
        wheel = build_wheel(tmp_path, {MODULE: "# TODO: ask Bob"})
        settings = Settings(forbid_comments=("todos",), keep=(MODULE,))
        assert find_in_wheel(wheel, settings).comments == ()


class TestCheck:
    """What `slimify check` says about it."""

    KEEP = ("--keep", "greetings/tests", "--keep", "greetings/c*")

    def check(self, directory: Path, source: str, *options: str) -> int:
        """Check a wheel where only one module matters."""
        wheel = build_wheel(directory, {MODULE: source})
        return main(["check", str(wheel), *self.KEEP, *options])

    def test_passes_unless_asked(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Comments are fine for most packages."""
        assert self.check(tmp_path, "# TODO: ask Bob") == 0
        assert capsys.readouterr().out.endswith(": ok\n")

    def test_shows_the_place_and_the_text(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """That is enough to find it in the repository."""
        source = "x = 1\n# TODO: ask Bob"
        assert self.check(tmp_path, source, "--forbid-comments", "todos") == 1
        output = capsys.readouterr().out
        assert ": 1 forbidden comment\n" in output
        assert f"Comments:\n  {MODULE}:2  # TODO: ask Bob\n" in output

    def test_shortens_the_list_unless_asked(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Without slimming, a wheel can hold thousands."""
        source = "\n".join(f"# number {n}" for n in range(12))
        options = ("--forbid-comments", "all")
        assert self.check(tmp_path, source, *options) == 1
        output = capsys.readouterr().out
        assert "12 forbidden comments" in output
        assert "and 2 more (use --all to list them)" in output
        assert self.check(tmp_path, source, *options, "--all") == 1
        assert "# number 11" in capsys.readouterr().out

    def test_fails_when_it_cannot_look(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Passing would suggest that the module has no comments."""
        source = "print 'x'  # TODO: ask Bob"
        assert self.check(tmp_path, source, "--forbid-comments", "todos") == 1
        output = capsys.readouterr().out
        assert "1 file that can't be searched" in output
        assert f"This Python version can't read:\n  {MODULE}\n" in output


def test_unknown_kind_is_an_error() -> None:
    """A typing mistake must not turn the check off."""
    with pytest.raises(SettingsError, match="'todo' is not one of"):
        Settings(forbid_comments=("todo",))
