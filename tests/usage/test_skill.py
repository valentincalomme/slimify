"""Tests that the instructions for coding agents are true, and reach the agent.

An agent follows them without checking, so a wrong command there costs more than in a
page that a person reads.
"""

import re
import shlex
from collections.abc import Iterator
from pathlib import Path

import pytest

import slimify
from slimify._options import DOCUMENTATION
from slimify._skill import FOLDERS, SKILL
from slimify.cli import main
from slimify.settings import load_settings
from tests.usage.files import prepare, serve_releases
from tests.usage.test_completeness import commands
from tests.usage.test_examples import DOCS

TEXT = SKILL.read_text(encoding="utf-8")


@pytest.fixture
def _project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Work in a directory with the wheels of the examples, and an index."""
    prepare(tmp_path)
    monkeypatch.chdir(tmp_path)
    with serve_releases(tmp_path / "releases") as url:
        monkeypatch.setenv("PIP_INDEX_URL", url)
        yield


class TestAgentsCanFindThem:
    """Tools look in a fixed place, and skip a skill that breaks the rules."""

    def test_where_tools_look_in_a_package(self) -> None:
        """See https://library-skills.io/create/."""
        package = Path(slimify.__file__).parent
        assert package / ".agents/skills/slimify/SKILL.md" == SKILL

    def test_in_the_right_format(self) -> None:
        """See https://agentskills.io/specification."""
        _, header, _ = TEXT.split("---\n", maxsplit=2)
        fields = dict(line.split(": ", maxsplit=1) for line in header.splitlines())
        assert fields.keys() == {"name", "description"}
        assert fields["name"] == SKILL.parent.name
        assert len(fields["description"]) <= 1024, "the description is too long"
        # In YAML, these would start something else than text.
        assert not re.search(r": | #", fields["description"])

    def test_at_the_end_of_the_help(self, capsys: pytest.CaptureFixture[str]) -> None:
        """Most people install slimify as a tool, where nothing looks for skills."""
        with pytest.raises(SystemExit):
            main(["--help"])
        *_, documentation, instructions = capsys.readouterr().out.splitlines()
        assert documentation.endswith(DOCUMENTATION)
        assert instructions.endswith(str(SKILL)), "the path is broken over lines"


@pytest.mark.usefixtures("_project")
class TestWhatTheySayIsTrue:
    """Everything that an agent could copy works."""

    def test_every_command_is_there(self) -> None:
        """An agent may not look for what isn't in the table."""
        named = re.findall(r"^\| `slimify (\w+)", TEXT, flags=re.MULTILINE)
        assert sorted(named) == sorted(commands())

    def test_the_commands_in_the_table_work(self) -> None:
        """They run in this order, because some need what another one wrote."""
        for line in re.findall(r"^\| `slimify ([^`]+)`", TEXT, flags=re.MULTILINE):
            assert main(shlex.split(line)) == 0, line

    def test_the_steps_work(self) -> None:
        """The last one writes the smaller wheel."""
        _, _, rest = TEXT.partition("## Make a wheel smaller\n")
        steps, _, _ = rest.partition("\n## ")
        lines = re.findall(r"`slimify ([^`]+)`", steps)
        for line in lines:
            assert main(shlex.split(line)) == 0, line
        assert list(Path("slimmed").glob("*.whl")), f"{lines[-1]} wrote no wheel"

    def test_the_settings_are_valid(self) -> None:
        """A wrong key or value is an error."""
        [example] = re.findall(r"```toml\n(.*?)```", TEXT, flags=re.DOTALL)
        Path("pyproject.toml").write_text(example, encoding="utf-8")
        assert load_settings(environ={}).docstrings == ("private:all",)

    def test_the_links_go_to_pages(self) -> None:
        """The pages of the site have the names of the files."""
        pages = re.findall(rf"\({re.escape(DOCUMENTATION)}([^)]+)/\)", TEXT)
        assert pages, "there are no links"
        assert [page for page in pages if not (DOCS / f"{page}.md").is_file()] == []


def test_the_command_writes_where_agents_look() -> None:
    """The guide names both directories, and so does the text itself."""
    guide = (DOCS / "guides" / "agents.md").read_text(encoding="utf-8")
    assert 'run_on_itself("slimify skill")' in guide
    assert [folder for folder in FOLDERS if f"`{folder}`" not in TEXT] == []
