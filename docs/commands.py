"""Gives the pages what they can't get from a file.

The reference gets what the command line interface knows about itself. The guides get
what slimify makes of its own wheel and code, worked out each time the site is built.
"""

import argparse
import ast
import base64
import difflib
import hashlib
import html
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Iterable, Iterator, Mapping
from functools import partial
from pathlib import Path, PurePosixPath

import yaml
from pymdownx.superfences import SuperFencesException
from zensical.extensions.macros import MacroEnv

from docs.study import read_results
from slimify import (
    __version__,
    _advice,
    _code,
    _comments,
    _rules,
    _source,
    _target,
    _trim,
    makeup,
)
from slimify._options import build_parser
from slimify._source import slim_source
from slimify.settings import (
    CONFIG_FILES,
    KEYS,
    Comments,
    Docstrings,
    Settings,
    format_size,
    load_settings,
)
from slimify.slimming import slim_wheel

ROOT = Path(__file__).parent.parent
REPOSITORY = "https://github.com/valentincalomme/slimify"

# A shorter function rarely shows enough of the code around a change
SHORTEST_EXAMPLE = 10


def define_env(env: MacroEnv) -> None:
    """Make the parser and its commands available. Zensical calls this for a page."""
    parser = build_parser()
    [commands] = [
        action
        for action in parser._actions
        if isinstance(action, argparse._SubParsersAction)
    ]
    for command in commands.choices.values():
        # Otherwise the terminal that builds the site decides on these.
        command.formatter_class = partial(argparse.HelpFormatter, width=80)
        command.color = False
    env.variables["parser"] = parser
    env.variables["commands"] = commands.choices.values()
    options = {
        option: action.help
        for command in commands.choices.values()
        for option, action in command._option_string_actions.items()
    }
    env.variables["settings"] = [
        (key, f"SLIMIFY_{name.upper()}", options[f"--{key}"])
        for key, name in KEYS.items()
    ]
    env.variables["config_files"] = CONFIG_FILES
    env.variables["comments"] = tuple(Comments)
    env.variables["docstrings"] = tuple(Docstrings)
    action = yaml.safe_load((ROOT / "action.yml").read_text(encoding="utf-8"))
    env.variables["action_inputs"] = action["inputs"]
    env.variables["version"] = __version__
    env.variables["commit"] = _find_commit()
    env.variables["recipes"] = _find_recipes()
    env.variables["issue_forms"] = tuple(_find_issue_forms())
    env.variables["study"] = read_results()
    # The page about what slimify recognizes shows the lists in these. A name that is
    # gone fails the build.
    env.variables["advice"] = _advice
    env.variables["code"] = _code
    env.variables["comment_rules"] = _comments
    env.variables["makeup"] = makeup
    env.variables["rules"] = _rules
    env.variables["source"] = _source
    env.variables["target"] = _target
    env.variables["trim"] = _trim
    env.macro(names)
    env.macro(format_size)
    env.macro(percent)
    env.macro(terabytes)
    env.macro(tables)
    env.macro(run_on_itself)
    env.macro(change_itself)
    env.macro(measure_itself)
    env.macro(recording)


def tables(command: argparse.ArgumentParser) -> Iterator[tuple[str, dict[str, str]]]:
    """Yield the title of each group of arguments, with the help for each of them."""
    formatter = command._get_formatter()
    for group in command._action_groups:
        rows = {
            formatter._format_action_invocation(action): formatter._expand_help(action)
            for action in group._group_actions
            if action.dest != "help"
        }
        if rows:
            yield str(group.title).capitalize(), rows


def names(values: Iterable[str]) -> str:
    """Write names as code, in the order of the alphabet, because sets have none."""
    return ", ".join(f"`{value}`" for value in sorted(values, key=str.lower))


def percent(share: float, digits: int = 1) -> str:
    """Write a part of 1 as a percentage."""
    return f"{share:.{digits}%}"


def terabytes(size: float) -> str:
    """Write an estimate in bytes with two digits, because the rest means nothing."""
    return f"{float(f'{size / 1e12:.2g}'):,g} TB"


def run_on_itself(*commands: str) -> str:
    """Run commands on the wheel of slimify, and show them with their output.

    They run in an empty directory, so the settings of this repository don't count. An
    image that they make is shown below the output.
    """
    # What the options do should not depend on who builds the site
    environ = {k: v for k, v in os.environ.items() if not k.startswith("SLIMIFY_")}
    environ["NO_COLOR"] = "1"
    shown = []
    with tempfile.TemporaryDirectory() as name:
        directory = Path(name)
        (directory / "dist").mkdir()
        shutil.copy(_find_wheel(), directory / "dist")
        for command in commands:
            program, *words = shlex.split(command)
            if program != "slimify":
                message = f"only slimify can run here, not {program}"
                raise ValueError(message)
            result = subprocess.run(
                [sys.executable, "-m", "slimify", *_expand(words, directory)],
                cwd=directory,
                env=environ,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                encoding="utf-8",
                check=False,
            )
            # 1 is an answer, for example that a wheel is too large
            if result.returncode not in {0, 1}:
                message = f"{command} failed:\n{result.stdout}"
                raise RuntimeError(message)
            shown.append(f"$ {command}\n{result.stdout.strip()}\n")
        images = [_show_image(path) for path in sorted(directory.glob("*.svg"))]
    return "\n\n".join(["```console\n" + "\n".join(shown) + "```", *images])


def change_itself(
    comments: str = "none", docstrings: str = "none", code: str = "none"
) -> str:
    """Show what a setting changes in the shortest suitable function of slimify.

    The function is looked up, and not named in the page, so nobody has to change the
    page when they change the code.
    """
    settings = _settings(comments, docstrings, code)
    examples = []
    for path in sorted((ROOT / "src" / "slimify").glob("*.py")):
        source = path.read_bytes()
        before = source.decode().splitlines()
        installed = PurePosixPath("slimify", path.name)
        after = slim_source(source, settings, installed).decode().splitlines()
        examples += [
            (end - start, path.name, start, before[start:end], after[start:end])
            for start, end in _functions(source)
            if before[start:end] != after[start:end] and end - start >= SHORTEST_EXAMPLE
        ]
    if not examples:
        return "No function of slimify has anything that this removes."
    length, name, _, old, new = min(examples)
    # The first three lines are the names of the files, and the position
    changes = list(difflib.unified_diff(old, new, n=length, lineterm=""))[3:]
    return "\n".join([f'```diff title="src/slimify/{name}"', *changes, "```"])


def measure_itself(
    comments: str = "none", docstrings: str = "none", code: str = "none"
) -> str:
    """Say how much smaller a setting makes the wheel of slimify."""
    settings = _settings(comments, docstrings, code)
    report = slim_wheel(_find_wheel(), settings=settings)
    return f"{1 - report.new_size / report.size:.1%}"


def recording(name: str, description: str) -> str:
    """Show a recording of the terminal on a page in a folder such as `guides`.

    They are made after the site is built, and only when it is published. An image in
    Markdown would fail the build, because it isn't there yet. So this looks for the
    script.
    """
    script = ROOT / "docs" / "recordings" / f"{name}.tape"
    if not script.exists():
        message = f"{script} doesn't exist"
        raise FileNotFoundError(message)
    # Seen from the Markdown file. Zensical makes it fit the address of the page.
    source = f"../assets/recordings/{name}.gif"
    # Some are far down the page, or in a tab that the reader never opens
    return f'<img alt="{html.escape(description)}" src="{source}" loading="lazy">'


def draw(source: str, *_: object, **__: object) -> str:
    """Turn a `d2` code block into a drawing. Zensical calls this for each of them.

    The drawing is part of the page, not an image, so that extra.css can give it the
    colours of the site, in light and dark mode.
    """
    # D2 drops the other layout engines after version 0.12, including its default.
    options = ["--layout=tala", "--pad=2", "--background=transparent", "--no-xml-tag"]
    # mise has the version in .config/mise.docs.toml. Without it, use what is installed.
    mise = ["mise", "--env", "docs", "exec", "--"] if shutil.which("mise") else []
    # Two drawings on one page may not share the names that their styles use.
    salt = hashlib.sha256(source.encode()).hexdigest()
    try:
        result = subprocess.run(
            [*mise, "d2", *options, f"--salt={salt}", "--stdout-format=svg", "-"],
            cwd=ROOT,
            input=source,
            capture_output=True,
            encoding="utf-8",
            check=True,
        )
    except (OSError, subprocess.CalledProcessError) as error:
        # After any other exception, the page shows the source and the build succeeds.
        reason = getattr(error, "stderr", None) or error
        hint = "To install D2, see docs/contributing/setup.md."
        message = f"D2 can't draw this:\n{source}\n{reason}\n{hint}"
        raise SuperFencesException(message) from error
    return f'<div class="d2">{result.stdout}</div>'


def _show_image(path: Path) -> str:
    """Put an image in the page itself, because there is no file to link to."""
    data = base64.b64encode(path.read_bytes()).decode()
    return f'<img alt="{path.name}" src="data:image/svg+xml;base64,{data}">'


def _find_commit() -> str:
    """Return the commit of this version, to show how to pin it.

    Git knows it once the version is released, and the site is published after that. No
    file can hold it, because it includes the files. A pull request for a release and a
    checkout without tags get a text in its place, so the site can still be built.
    """
    tag = f"v{__version__}"
    git = shutil.which("git") or "git"
    result = subprocess.run(
        [git, "rev-parse", "--verify", "--quiet", f"{tag}^{{commit}}"],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        encoding="utf-8",
        check=False,
    )
    return result.stdout.strip() or f"<commit of {tag}>"


def _find_recipes() -> dict[str, dict[str, str]]:
    """Return the commands in the justfile with their descriptions, for each group."""
    recipes = json.loads(_run_just("--dump", "--dump-format=json"))["recipes"]
    groups: dict[str, dict[str, str]] = {}
    # The JSON is sorted by name, and the justfile starts with what people need first.
    for name in _run_just("--summary", "--unsorted").split():
        recipe = recipes[name]
        needed = [
            parameter["name"].upper()
            for parameter in recipe["parameters"]
            if parameter["kind"] == "singular" and parameter["default"] is None
        ]
        # An attribute without a value is only text.
        attributes = [a for a in recipe["attributes"] if isinstance(a, Mapping)]
        for group in [a["group"] for a in attributes if "group" in a]:
            rows = groups.setdefault(group, {})
            rows[" ".join(["just", name, *needed])] = recipe["doc"]
    return groups


def _find_issue_forms() -> Iterator[tuple[str, str, str]]:
    """Yield the name, description and address of each form for issues on GitHub."""
    # GitHub sorts them by file name too
    for path in sorted((ROOT / ".github" / "ISSUE_TEMPLATE").glob("*.yml")):
        if path.name != "config.yml":
            form = yaml.safe_load(path.read_text(encoding="utf-8"))
            address = f"{REPOSITORY}/issues/new?template={path.name}"
            yield form["name"], form["description"], address


def _run_just(*options: str) -> str:
    result = subprocess.run(
        # The one that builds the site, wherever it is installed.
        # ruff: ignore[start-process-with-partial-path]
        ["just", *options],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        encoding="utf-8",
        check=True,
    )
    return result.stdout


def _settings(comments: str, docstrings: str, code: str) -> Settings:
    """Read the values as the command line does, where `none` changes nothing."""
    environ = {
        "SLIMIFY_COMMENTS": comments,
        "SLIMIFY_DOCSTRINGS": docstrings,
        "SLIMIFY_CODE": code,
    }
    return load_settings(directory=ROOT / "docs", environ=environ)


def _find_wheel() -> Path:
    """Return the wheel of slimify, which the recipes in the justfile build first."""
    wheels = list((ROOT / "dist").glob("*.whl"))
    if len(wheels) != 1:
        message = "dist has to hold one wheel. Use `just docs` or `just serve-docs`."
        raise FileNotFoundError(message)
    return wheels[0]


def _expand(words: list[str], directory: Path) -> Iterator[str]:
    """Fill in patterns such as `dist/*.whl`, as a shell does."""
    for word in words:
        found = sorted(directory.glob(word)) if "*" in word else []
        yield from [path.relative_to(directory).as_posix() for path in found] or [word]


def _functions(source: bytes) -> Iterator[tuple[int, int]]:
    """Yield the lines of each function, from the first decorator on."""
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            first = min([node, *node.decorator_list], key=lambda part: part.lineno)
            yield first.lineno - 1, node.end_lineno or node.lineno
