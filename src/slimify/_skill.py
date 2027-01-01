"""Writes the instructions for coding agents, in the Agent Skills format."""

from pathlib import Path

# https://library-skills.io looks in this folder of each installed package.
SKILL = Path(__file__).parent / ".agents" / "skills" / "slimify" / "SKILL.md"
# Several agents share the first folder, and Claude Code reads the second.
FOLDERS = (".agents/skills", ".claude/skills")
# A comment in the skill, which tells our copies from what someone wrote themselves.
MARK = b"<!-- Written by `slimify skill`."


class SkillError(Exception):
    """The instructions can't be written without losing something else."""


def write_skill(project: Path) -> list[Path]:
    """Copy the instructions to where agents look in a project, or change nothing."""
    text = SKILL.read_bytes()
    copies = _copies(project)
    for copy in copies:
        # Library Skills makes a link to the installed package. Writing there would
        # change the package, and with uv also its cache.
        is_link = copy.is_symlink() or copy.parent.is_symlink()
        if is_link or (copy.exists() and MARK not in copy.read_bytes()):
            msg = f"{copy} was not written by slimify, so nothing was changed"
            raise SkillError(msg)
    for copy in copies:
        copy.parent.mkdir(parents=True, exist_ok=True)
        copy.write_bytes(text)
    return copies


def find_outdated(project: Path) -> list[Path]:
    """Return the copies that are missing, or that another version wrote."""
    text = SKILL.read_bytes()
    return [
        copy
        for copy in _copies(project)
        # Git on Windows can change the line endings
        if not copy.exists() or copy.read_bytes().replace(b"\r\n", b"\n") != text
    ]


def _copies(project: Path) -> list[Path]:
    """Return where agents look in a project."""
    return [project / folder / "slimify" / "SKILL.md" for folder in FOLDERS]
