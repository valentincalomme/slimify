"""Tests for `slimify inspect`."""

import hashlib
import json
from pathlib import Path

import pytest

from tests.cli.conftest import Slimify
from tests.conftest import MakeWheel
from tests.demo import build_package, build_wheel

FILES = {
    "demo/__init__.py": "",
    **{f"demo/tests/test_{n:02}.py": "def test(): ..." for n in range(12)},
}


def random_text(size: int) -> str:
    """Return text that can hardly be compressed."""
    return hashlib.shake_128(b"text").hexdigest(size)


class TestInspect:
    """`slimify inspect` shows what a wheel is made of, and what it could lose."""

    def test_lists_files_and_savings(
        self, make_wheel: MakeWheel, slimify: Slimify, subtests: pytest.Subtests
    ) -> None:
        """The report shows the largest files and sums up the rest."""
        result = slimify("inspect", make_wheel(FILES))
        assert result.code == 0
        with subtests.test("the wheel and its size"):
            assert result.out.startswith("demo-1.0-py3-none-any.whl (")
        with subtests.test("how many files there are of a kind"):
            assert "Tests: 12 files" in result.out
        with subtests.test("ten files at most"):
            assert "demo/tests/test_09.py" in result.out
            assert "demo/tests/test_10.py" not in result.out
            assert "in 2 more (use --all to list them)" in result.out
        with subtests.test("what removing them saves"):
            assert "Without 12 files, the wheel would be about" in result.out

    def test_all_lists_every_file(
        self, make_wheel: MakeWheel, slimify: Slimify
    ) -> None:
        """With --all, nothing is summed up."""
        result = slimify("inspect", "--all", make_wheel(FILES))
        assert result.code == 0
        tests = [path for path in FILES if "tests" in path]
        assert [path for path in tests if path not in result.out] == []
        assert "more" not in result.out

    def test_says_when_a_wheel_is_tidy(
        self, make_wheel: MakeWheel, slimify: Slimify
    ) -> None:
        """An empty list could also mean that something went wrong."""
        result = slimify("inspect", make_wheel({"demo/__init__.py": ""}))
        assert result.code == 0
        assert "No unnecessary files found." in result.out

    def test_json_is_complete(
        self, make_wheel: MakeWheel, slimify: Slimify, subtests: pytest.Subtests
    ) -> None:
        """Unlike the text, it holds every file and exact sizes."""
        wheel = make_wheel(FILES)
        result = slimify("inspect", "--json", wheel)
        assert result.code == 0
        [report] = json.loads(result.out)
        with subtests.test("the wheel"):
            assert report["wheel"] == str(wheel)
            assert report["size"] == wheel.stat().st_size
        with subtests.test("every file"):
            assert len(report["flagged"]) == 12
            assert report["flagged"][0]["category"] == "tests"
        with subtests.test("savings add up"):
            assert report["savings"] == sum(f["savings"] for f in report["flagged"])
        with subtests.test("no file is in use"):
            assert report["in_use"] == []

    def test_json_has_the_makeup(
        self, wheel: Path, slimify: Slimify, subtests: pytest.Subtests
    ) -> None:
        """It tells what the space is used for."""
        result = slimify("inspect", wheel, "--json")
        assert result.code == 0
        [report] = json.loads(result.out)
        with subtests.test("the parts add up to the wheel"):
            assert sum(part["size"] for part in report["parts"]) == report["size"]
        with subtests.test("code is divided"):
            kinds = {part["kind"] for part in report["parts"]}
            assert kinds >= {"code", "comments", "docstrings", "tests"}
        with subtests.test("largest files"):
            assert len(report["largest"]) == 5

    def test_says_what_narrower_wheels_would_save(
        self, make_wheel: MakeWheel, slimify: Slimify, subtests: pytest.Subtests
    ) -> None:
        """Only if it is worth the trouble, unless someone asks for everything."""
        code = "import sys\nif sys.platform == 'win32':\n    import winreg\n"
        hint = "It could be smaller if it were only for:"
        wheel = make_wheel({"demo/a.py": code})
        with subtests.test("text"):
            result = slimify("inspect", wheel)
            assert hint in result.out
            assert "Linux (" in result.out
        with subtests.test("Markdown"):
            result = slimify("inspect", wheel, "--markdown")
            assert "A wheel for only Linux could be " in result.out
        large = make_wheel({"demo/a.py": code, "demo/b.txt": random_text(20_000)})
        with subtests.test("hardly worth it"):
            assert hint not in slimify("inspect", large).out
            assert hint in slimify("inspect", large, "--all").out

    def test_goes_on_after_a_wheel_that_can_not_be_read(
        self,
        make_wheel: MakeWheel,
        tmp_path: Path,
        slimify: Slimify,
        subtests: pytest.Subtests,
    ) -> None:
        """Every readable wheel is still reported, and the exit code tells."""
        result = slimify("inspect", tmp_path / "missing.whl", make_wheel(FILES))
        assert result.code == 2
        with subtests.test("the missing wheel is named"):
            assert "missing.whl: No such file or directory" in result.err
        with subtests.test("the other one is reported"):
            assert "Tests: 12 files" in result.out

    def test_escapes_control_characters(
        self, make_wheel: MakeWheel, slimify: Slimify
    ) -> None:
        """A file name in a wheel can't send commands to the terminal."""
        wheel = make_wheel({"demo/tests/\x1b[2J\u00e9.txt": ""})
        assert r"demo/tests/\x1b[2J\xe9.txt" in slimify("inspect", wheel).out

    def test_markdown_escapes_file_names(
        self, tmp_path: Path, slimify: Slimify
    ) -> None:
        """The name of a file can't break the table or add a link.

        Windows can't have such a file, but it can have a wheel with one.
        """
        extra = {"greetings/a|b`[x](y).bin": bytes(range(256)) * 90}
        result = slimify("inspect", build_wheel(tmp_path, extra), "--markdown")
        assert result.code == 0
        assert r"| `greetings/a\|b'[x](y).bin` |" in result.out


class TestInspectPackage:
    """`slimify inspect --package` downloads a wheel, so nobody has to."""

    def test_finds_a_package_by_name(self, index: Path, slimify: Slimify) -> None:
        """Users look at packages that they consider adding."""
        build_package(index, "other", 10)
        result = slimify("inspect", "--package", "other")
        assert result.code == 0
        assert "other-1.0-py3-none-any.whl (" in result.out

    @pytest.mark.usefixtures("index")
    def test_says_when_there_is_no_such_package(self, slimify: Slimify) -> None:
        """It is an error like that of a missing file."""
        result = slimify("inspect", "--package", "nope")
        assert result.code == 2
        assert "pip can't find" in result.err

    def test_takes_a_file_or_a_name(self, wheel: Path, slimify: Slimify) -> None:
        """With both, it isn't clear which one is meant."""
        result = slimify("inspect", wheel, "--package", "other")
        assert result.code == 2
        assert "or --package to download one" in result.err


class TestInspectDependencies:
    """`slimify inspect --dependencies` shows what users download in total."""

    @pytest.fixture
    def app(self, tmp_path: Path, index: Path) -> Path:
        """Build a package with one dependency, which only an extra needs."""
        build_package(index, "other", 5000)
        return build_package(tmp_path, "app", 10, ["other; extra == 'more'"])

    def test_leaves_out_extras(self, app: Path, slimify: Slimify) -> None:
        """Most users install a package without them."""
        result = slimify("inspect", app, "--dependencies")
        assert result.code == 0
        assert "No dependencies, for Python 3" in result.out

    def test_shows_them_in_every_kind_of_output(
        self, app: Path, index: Path, slimify: Slimify, subtests: pytest.Subtests
    ) -> None:
        """An extra counts when it is asked for."""
        command = ("inspect", app, "--dependencies", "--extras", "more")
        with subtests.test("text"):
            assert "With 1 dependency, it is" in slimify(*command).out
        with subtests.test("Markdown"):
            assert "| `other 1.0` | 5" in slimify(*command, "--markdown").out
        with subtests.test("JSON"):
            result = slimify(*command, "--json")
            assert result.code == 0
            [report] = json.loads(result.out)
            [other] = index.iterdir()
            assert report["dependencies"]["size"] == other.stat().st_size
            assert report["dependencies"]["packages"][0]["needed_by"] == ["app"]

    def test_has_to_be_asked_for(self, app: Path, slimify: Slimify) -> None:
        """Looking them up needs a network, which not every machine has."""
        result = slimify("inspect", app, "--json")
        assert result.code == 0
        assert "dependencies" not in json.loads(result.out)[0]

    @pytest.mark.parametrize(
        ("command", "message"),
        [
            pytest.param(
                ["inspect", "--extras", "more"],
                "only makes sense with --dependencies",
                id="inspect without dependencies",
            ),
            pytest.param(
                ["check", "--extras", "more"],
                "only makes sense with --max-total-size",
                id="check without a total",
            ),
            pytest.param(
                ["inspect", "--dependencies", "--extras", " more ,,other"],
                "no extra called 'other'",
                id="one unknown extra",
            ),
            pytest.param(
                ["inspect", "--dependencies", "--extras", "nope"],
                "no extra called 'nope'",
                id="only an unknown extra",
            ),
        ],
    )
    def test_refuses_extras_that_mean_nothing(
        self, app: Path, slimify: Slimify, command: list[str], message: str
    ) -> None:
        """A typo would otherwise look like a package without dependencies."""
        result = slimify(*command, app)
        assert result.code == 2
        assert message in result.err
