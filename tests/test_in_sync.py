"""Tests for facts that are written in more than one file.

Nobody should have to remember the other places. If a fact changes in one file, the test
fails and names the file that still has to follow.
"""

import re
import tomllib
from collections.abc import Iterator
from pathlib import Path

import pytest

from slimify import __version__
from slimify._options import build_parser
from slimify._rules import Category

ROOT = Path(__file__).parent.parent


def read(path: str) -> str:
    """Return the text of a file in the repository."""
    return (ROOT / path).read_text(encoding="utf-8")


def table(path: str, heading: str) -> list[str]:
    """Return the names in the first column of the table with this heading."""
    _, _, rest = read(path).partition(f"| {heading} |")
    rows, _, _ = rest.partition("\n\n")
    return re.findall(r"^\| `([^`]+)`", rows, flags=re.MULTILINE)


class TestPythonVersions:
    """The classifiers in pyproject.toml say which versions of Python are supported."""

    project = tomllib.loads(read("pyproject.toml"))["project"]
    supported = re.findall(r"Python :: (3\.\d+)", "\n".join(project["classifiers"]))
    oldest, newest = supported[0], supported[-1]

    def test_installers_accept_them(self) -> None:
        """Installers read another field than people do on PyPI."""
        assert self.project["requires-python"] == f">={self.oldest}"

    def test_the_justfile_has_them(self) -> None:
        """`just test-all` runs all of them, and other recipes the first or last."""
        text = read("justfile")
        named = dict(re.findall(r'^(\w+) := "(3\.\d+)"', text, flags=re.MULTILINE))
        minor = int(self.newest.removeprefix("3."))
        assert named == {
            "oldest": self.oldest,
            "newest": self.newest,
            "upcoming": f"3.{minor + 1}",
        }
        assert re.findall(r'\(test-on "([^"]+)"\)', text) == self.supported

    @pytest.mark.parametrize("workflow", ["ci", "full-tests"])
    def test_the_workflows_test_them(self, workflow: str) -> None:
        """Both have a list with every version."""
        text = read(f".github/workflows/{workflow}.yml")
        listed = re.findall(r'^ +- "(3\.\d+)"$', text, flags=re.MULTILINE)
        assert listed == self.supported

    def test_other_systems_test_the_oldest_and_newest(self) -> None:
        """Pull requests leave out the versions in between on macOS and Windows."""
        text = read(".github/workflows/ci.yml")
        found = re.findall(r'\{ os: (\w+), python: "([^"]+)" \}', text)
        assert found == [
            (system, version)
            for system in ("macos", "windows")
            for version in (self.oldest, self.newest)
        ]

    @pytest.mark.parametrize("page", ["README.md", "docs/start/index.md"])
    def test_the_documentation_names_the_oldest(self, page: str) -> None:
        """Both tell what you need before you install slimify."""
        assert f"You need Python {self.oldest} or later." in read(page)


def test_the_changelog_has_this_version() -> None:
    """A version that was set without `just release` would have no release notes."""
    assert f"\n## {__version__} (" in read("CHANGELOG.md")


@pytest.mark.parametrize("page", ["README.md", "docs/start/index.md"])
def test_a_final_version_is_not_called_a_trial(page: str) -> None:
    """Without a final version, installers need an option to find slimify."""
    is_trial = "rc" in __version__
    assert is_trial or "--pre" not in read(page), (
        f"{__version__} is a final version, so remove the text about the trial "
        f"from {page}, and the option from the command"
    )


@pytest.mark.parametrize(
    "path", ["docs/guides/hatch.md", "tests/usage/hatch/pyproject.toml"]
)
def test_the_hook_asks_for_a_final_version(path: str) -> None:
    """Until there is one, only a trial version in the requirement gets a trial."""
    [version] = re.findall(r'"slimify >= ([^"]+)"', read(path))
    is_trial = "rc" in __version__
    assert is_trial or "rc" not in version, (
        f"{__version__} is a final version, so ask for that in {path}"
    )


@pytest.mark.parametrize("name", ["inspect", "slim"])
def test_the_readme_shows_the_example(name: str) -> None:
    """The README can't include files, so it holds a copy."""
    example = read(f"tests/usage/{name}.console")
    assert f"```console\n{example}```" in read("README.md"), (
        f"copy tests/usage/{name}.console to the README"
    )


def test_the_badge_for_coverage_finds_the_limit() -> None:
    """The badge asks shields.io for a value in a file on main."""
    address = r"main%2F([^&]+)&query=%24\.([\w.]+)"
    [(path, query)] = re.findall(address, read("README.md"))
    value = tomllib.loads(read(path.replace("%2F", "/")))
    for key in query.split("."):
        value = value[key]
    assert value == 100, f"{query} in {path} is not the limit"


@pytest.mark.parametrize(
    "path",
    [
        "README.md",
        "docs/guides/action.md",
        "tests/usage/automate/ci.yml",
        "tests/usage/automate/release.yml",
    ],
)
def test_the_examples_use_inputs_of_the_action(path: str) -> None:
    """GitHub only warns about an input that doesn't exist, and goes on without it."""
    inputs, _, _ = read("action.yml").partition("\nruns:")
    names = re.findall(r"^  ([\w-]+):$", inputs, flags=re.MULTILINE)
    step = r"uses: valentincalomme/slimify@.+\n +with:\n((?: +[\w-]+: .+\n)+)"
    steps = re.findall(step, read(path))
    assert steps, f"{path} has no step with inputs"
    used = {name for text in steps for name in re.findall(r"([\w-]+): ", text)}
    assert used - set(names) == set()


def test_every_category_of_files_is_explained() -> None:
    """People see these names in the JSON of `slimify inspect`."""
    assert table("docs/guides/slimming.md", "Category") == list(Category)


def test_hooks_have_no_versions_of_their_own() -> None:
    """A hook from another repository can run another version than uv.lock has."""
    hooks = read(".pre-commit-config.yaml")
    sources = set(re.findall(r"^ *- repo: (\S+)", hooks, flags=re.MULTILINE))
    assert sources == {"builtin", "local"}, (
        "add the tool to pyproject.toml and `just lint` instead of a hook"
    )


def test_the_types_of_commits_are_explained() -> None:
    """Commitizen accepts what its pattern lists."""
    [types] = re.findall(r"\((feat\|[a-z|]+)\)", read(".config/commitizen.toml"))
    page = "docs/contributing/pull-requests.md"
    assert table(page, "Type") == types.split("|")


def test_the_commands_for_contributors_exist() -> None:
    """A recipe in the justfile can get another name."""
    text = read("justfile")
    recipes = set(re.findall(r"^([a-z][\w-]*)(?: .*?)?:(?!=)", text, re.MULTILINE))
    pages = [ROOT / "changes/README.md", *(ROOT / "docs").rglob("*.md")]
    used = {
        (path.name, name)
        for path in pages
        for name in re.findall(
            r"(?:`|^|-- )just ([a-z][\w-]*)",
            path.read_text(encoding="utf-8"),
            flags=re.MULTILINE,
        )
    }
    assert used
    assert {(page, name) for page, name in used if name not in recipes} == set()


def test_people_without_mise_know_what_to_install() -> None:
    """They follow a table, because the files of mise mean nothing to them."""
    guide = read("docs/contributing/setup.md").lower().replace(" ", "")
    files = [f".config/{path.name}" for path in ROOT.glob(".config/mise*.toml")]
    assert files
    for file in files:
        assert f"`{file}`" in guide
        for tool in tomllib.loads(read(file))["tools"]:
            # Such as ffmpeg, from github:jellyfin/jellyfin-ffmpeg
            name = re.split(r"[/:-]", tool)[-1].lower()
            assert f"[{name}]" in guide, f"{tool} from {file} is not in the table"


def test_the_drawing_of_the_modules_is_right() -> None:
    """Each arrow is an import, and each import is an arrow or a way along them."""
    text = read("docs/contributing/architecture.md")
    [drawing] = re.findall(r"```d2\n(.*?)```", text, flags=re.DOTALL)
    arrows = {
        (user, used)
        for line in drawing.splitlines()
        for users, _, targets in [line.partition(" -> ")]
        for user in users.strip("[]").split("; ")
        for used in targets.strip("[]").split("; ")
        if used
    }
    # The page says that it leaves these out.
    left_out = {"settings", "_log", "_progress"}
    imports = {pair for pair in find_imports() if pair[1] not in left_out}
    assert arrows <= imports, "an arrow without an import"

    ways = set(arrows)
    while more := {(a, d) for a, b in ways for c, d in arrows if b == c} - ways:
        ways |= more
    assert imports <= ways, "an import without an arrow"


def find_imports() -> Iterator[tuple[str, str]]:
    """Yield each module that uses another one, with the one it uses."""
    for path in (ROOT / "src" / "slimify").glob("*.py"):
        if path.stem != "__main__":
            text = path.read_text(encoding="utf-8")
            for name in re.findall(r"^from slimify\.(\w+) import", text, re.MULTILINE):
                yield path.stem, name


def test_the_form_for_bugs_asks_for_what_exists() -> None:
    """Someone with a problem should not be sent to a command that is gone."""
    form = read(".github/ISSUE_TEMPLATE/bug.yml")
    options = build_parser().parse_args(["config", "--comments", "all", "--verbose"])
    assert "`slimify config --comments all`" in form
    assert "`--verbose`" in form
    assert options.command == "config"


def test_the_form_for_files_asks_for_what_exists() -> None:
    """It asks for the log, which says why files stay."""
    form = read(".github/ISSUE_TEMPLATE/file.yml")
    options = build_parser().parse_args(["inspect", "dist/demo.whl", "--verbose"])
    assert "`slimify inspect dist/*.whl --verbose`" in form
    assert options.command == "inspect"


def test_the_required_check_waits_for_every_job() -> None:
    """The rules of main only see `ci passed`, so a job it misses can fail freely."""
    _, _, text = read(".github/workflows/ci.yml").partition("\njobs:\n")
    jobs = re.findall(r"^  ([\w-]+):$", text, flags=re.MULTILINE)
    [needs] = re.findall(r"^    needs: \[(.+)\]$", text, flags=re.MULTILINE)
    assert [*needs.split(", "), "passed"] == jobs
