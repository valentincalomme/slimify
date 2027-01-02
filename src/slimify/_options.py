"""The commands and options of the command line, and what `--help` says."""

import argparse

from slimify import __version__
from slimify._as_text import SHOWN_PER_CATEGORY
from slimify._code import AUTOMATIC
from slimify._skill import SKILL
from slimify.history import RELEASES
from slimify.settings import Code, Comments, Docstrings

DOCUMENTATION = "https://valentincalomme.github.io/slimify/"


class _MainParser(argparse.ArgumentParser):
    """Ends its help with where to read more, for people and for coding agents."""

    def format_help(self) -> str:
        """Return the help. An agent that doesn't know slimify starts here."""
        # Not in the epilog. The reference shows that, and this path is only right on
        # this computer. Argparse would also break a long path over two lines.
        return (
            f"{super().format_help()}\n"
            f"Documentation: {DOCUMENTATION}\n"
            f"Instructions for coding agents: {SKILL}\n"
        )


def build_parser() -> argparse.ArgumentParser:
    """Describe the commands and their options."""
    parser = _MainParser(
        prog="slimify",
        description="Keep Python wheels tidy and small.",
        epilog="A pattern such as `dist/*.whl` works for wheels, also on Windows. The "
        "exit code is 0 when a command succeeds, and 2 when something is wrong, such "
        "as a file that can't be read. `check`, `verify` and `slim --verify` use 1 "
        "when a wheel fails.",
    )
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(
        dest="command", required=True, parser_class=argparse.ArgumentParser
    )

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="print a log of what slimify does to stderr, to find out why something "
        "fails; the variable `SLIMIFY_VERBOSE=1` does the same",
    )
    files = argparse.ArgumentParser(add_help=False, parents=[common])
    group = files.add_argument_group("settings")
    group.add_argument(
        "--config",
        metavar="FILE",
        help="read settings from this file, instead of the first one in the current "
        "directory, such as `slimify.toml`, `.config/slimify.toml` or "
        "`pyproject.toml`",
    )
    group.add_argument(
        "--keep",
        action="append",
        metavar="PATTERN",
        help="leave these files alone, for example `demo/tests/public/*`; "
        "can be repeated",
    )
    group.add_argument(
        "--remove",
        action="append",
        metavar="PATTERN",
        help="treat these files as unnecessary too; can be repeated",
    )
    code = argparse.ArgumentParser(add_help=False, parents=[files])
    kinds = ", ".join(f"`{kind}`" for kind in Comments)
    parts = ", ".join(f"`{part}`" for part in Docstrings)
    statements = ", ".join(f"`{kind}`" for kind in Code)
    group = code.add_argument_group("settings for code")
    group.add_argument(
        "--comments",
        metavar="KINDS",
        help=f"comments to remove, separated by commas: {kinds}, or "
        "patterns such as `# region*`; licence notices always stay",
    )
    group.add_argument(
        "--docstrings",
        metavar="PARTS",
        help="parts of docstrings to remove, separated by commas: "
        f"{parts}; put a scope in front to remove them from some "
        "docstrings only, as in `sections,private:all`",
    )
    group.add_argument(
        "--code",
        metavar="KINDS",
        help=f"parts of the code to remove, separated by commas: {statements}; "
        "unlike the other settings, some of these change what the package can do; "
        f"`{'` and `'.join(sorted(AUTOMATIC))}` are automatic if the name of the wheel "
        "has a version or system, and `none` in front of the list switches that off",
    )

    limits = argparse.ArgumentParser(add_help=False)
    group = limits.add_argument_group("settings for limits")
    group.add_argument(
        "--max-size",
        metavar="SIZE",
        help="the largest size allowed, such as `500kB` or `2MB`",
    )
    group.add_argument(
        "--max-total-size",
        metavar="SIZE",
        help="the largest size allowed for the wheel and its dependencies together; "
        "asks pip what it would install here",
    )
    group.add_argument(
        "--include-dependencies",
        metavar="NAMES",
        help="count only these for the total, with everything that they need",
    )
    group.add_argument(
        "--exclude-dependencies",
        metavar="NAMES",
        help="don't count these for the total, nor what only they need",
    )
    group.add_argument(
        "--forbid-comments",
        metavar="KINDS",
        help="fail if modules or type stubs still hold these comments, written like "
        "`comments`; licence notices are fine, but a TODO next to one is not",
    )
    lookup = argparse.ArgumentParser(add_help=False)
    lookup.add_argument_group("settings").add_argument(
        "--index-url",
        metavar="URL",
        help="look up packages in this index, instead of the one that pip is set up "
        "for; the address can hold a password in the environment, but not in a file",
    )

    inspect = commands.add_parser(
        "inspect",
        parents=[files, lookup],
        help="show what wheels are made of, and which files are unnecessary",
        description="Show what takes the space in wheels, list the files that look "
        "unnecessary, and estimate how much smaller each wheel would be without them. "
        "The wheels are not changed. The exit code is 0, also when files are found.",
    )
    _set_up_inspect(inspect)

    slim = commands.add_parser(
        "slim",
        parents=[code, lookup],
        help="write smaller wheels",
        description="Write smaller copies of wheels, under the same names.",
    )
    _set_up_slim(slim)

    check = commands.add_parser(
        "check",
        parents=[files, limits, lookup],
        help="fail if wheels hold unnecessary files or are too large",
        description="Exit with 1 if a wheel holds unnecessary files or comments that "
        "you forbid, or is too large, by itself or with its dependencies.",
    )
    _set_up_check(check)

    compare = commands.add_parser(
        "compare",
        parents=[files, lookup],
        help="show what made a wheel larger or smaller than an older one",
        description="Show how much larger or smaller a wheel is than an older one, "
        "and which kinds of content and which files make the difference. The exit code "
        "is 0, also when the wheel grew.",
    )
    _set_up_compare(compare)

    history = commands.add_parser(
        "history",
        parents=[code, lookup],
        help="show and chart the size of every release, published and slimmed",
        description="Download the releases of a package, and show how large each wheel "
        "is, and how large slimify would make it with your settings. With `--output`, "
        "also draw a chart of both. The code of the package is not run.",
    )
    _set_up_history(history)

    verify = commands.add_parser(
        "verify",
        parents=[common],
        help="import every module of two wheels and compare the results",
        description="Import every module that both wheels have, and exit with 1 if "
        "one stops working or loses a name. With `--command`, also run your tests "
        "with each wheel. This runs the code of the package, so its "
        "dependencies have to be installed next to slimify.",
    )
    _set_up_verify(verify)

    diagnose = commands.add_parser(
        "diagnose",
        parents=[code],
        help="find the docstrings and files that a package breaks without, and why",
        description="Remove what the settings ask for, and search for the docstrings "
        "and files that the package breaks without. Show what needs them, and how "
        "that could change. This runs the code of the package, so its dependencies "
        "have to be installed next to slimify. The exit code is 0, also when something "
        "is needed.",
    )
    _set_up_diagnose(diagnose)

    badge = commands.add_parser(
        "badge",
        parents=[code],
        help="make a badge with the size of a wheel, and how much smaller it is",
        description="Print a badge with the size of a wheel, and how much it shrank.",
    )
    _set_up_badge(badge)

    commands.add_parser(
        "config",
        parents=[code, limits, lookup],
        help="show which settings are used, and where they come from",
        description="Print every setting with its value, and the option, variable or "
        "file that it comes from, and which values that one replaces. This has the "
        "format of `slimify.toml`, so someone else can use the same settings. Only "
        "the server of an address is shown, because the rest can hold a password. To "
        "see the settings of another command, give its options for settings to this "
        "one.",
    )

    commands.add_parser(
        "skill",
        parents=[common],
        help="write instructions for coding agents to the current directory",
        description="Write instructions that tell coding agents how to use slimify to "
        "`.agents/skills` and `.claude/skills` in the current directory. This replaces "
        "what an earlier version wrote. If one of the files is your own, nothing is "
        "written.",
    ).add_argument(
        "--check",
        action="store_true",
        help="write nothing, and exit with 1 if a file is missing or comes from "
        "another version of slimify",
    )

    return parser


def _set_up_inspect(parser: argparse.ArgumentParser) -> None:
    _add_wheels(parser)
    _add_output_options(parser).add_argument(
        "--markdown",
        action="store_true",
        help="print what the wheels are made of as Markdown tables",
    )

    parser.add_argument(
        "--package",
        metavar="NAME",
        help="download the wheel of a package and use that, for example `rich` or "
        "`rich==15.0.0`",
    )
    parser.add_argument(
        "--dependencies",
        action="store_true",
        help="show how much is downloaded along with each wheel, and because of which "
        "dependency; asks pip what it would install here",
    )
    _add_extras(parser)


def _set_up_slim(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("wheels", nargs="+", metavar="WHEEL", help="a `.whl` file")
    destination = parser.add_mutually_exclusive_group(required=True)
    destination.add_argument(
        "-o", "--output", metavar="DIRECTORY", help="where to write the new wheels"
    )
    destination.add_argument(
        "--in-place", action="store_true", help="replace the wheels"
    )
    destination.add_argument(
        "--dry-run",
        action="store_true",
        help="show what would change, without writing anything",
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="import every module of both wheels first, and only write the smaller one "
        "if nothing is different; runs the code of the package, with its dependencies "
        "in a temporary directory",
    )
    _add_command(parser, "with `--verify`, ")
    parser.add_argument(
        "--summary",
        metavar="FILE",
        help="also add a Markdown table with the old and new sizes to the end of this "
        "file, such as the summary of a job in GitHub Actions",
    )
    _add_output_options(parser)


def _set_up_check(parser: argparse.ArgumentParser) -> None:
    _add_wheels(parser)
    parser.add_argument(
        "--slim",
        action="store_true",
        help="check what `slimify slim` would make of each wheel, with the same "
        "settings, instead of the wheel as it is",
    )
    parser.add_argument(
        "--all", action="store_true", help="list every file and comment found"
    )
    _add_extras(parser)


def _set_up_compare(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "wheels",
        nargs="*",
        metavar="WHEEL",
        help="the old `.whl` file, and then the new one",
    )
    parser.add_argument(
        "--package",
        metavar="NAME",
        help="download the old wheel, for example `rich` for the latest release or "
        "`rich==15.0.0`",
    )
    parser.add_argument(
        "--build",
        action="store_true",
        help="build the new wheel from the project in the current directory",
    )
    _add_output_options(parser, show_all="list every file that changed in size")


def _set_up_history(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "package", metavar="PACKAGE", help="the name of a package, such as `rich`"
    )
    parser.add_argument(
        "-o",
        "--output",
        metavar="FILE",
        help="draw a chart, and write it to this `.svg` file",
    )
    parser.add_argument(
        "--limit",
        type=_positive,
        default=RELEASES,
        metavar="NUMBER",
        help="how many releases to measure at most, spread evenly from the first to "
        f"the last; {RELEASES} by default",
    )
    parser.add_argument(
        "--json", action="store_true", help="print the full report as JSON"
    )


def _positive(text: str) -> int:
    if not text.isdecimal() or not int(text):
        msg = f"{text!r} is not a number of releases, use for example 10"
        raise argparse.ArgumentTypeError(msg)
    return int(text)


def _set_up_verify(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("before", metavar="BEFORE", help="the original wheel")
    parser.add_argument("after", metavar="AFTER", help="the slimmed wheel")
    _add_command(parser)


def _set_up_diagnose(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("wheel", metavar="WHEEL", help="a `.whl` file")
    _add_command(parser)
    parser.add_argument(
        "-o",
        "--output",
        metavar="DIRECTORY",
        help="write the wheel without everything that it doesn't need",
    )
    _add_output_options(
        parser, show_all="list everything, and show long messages in full"
    )


def _set_up_badge(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("before", metavar="WHEEL", help="the original wheel")
    parser.add_argument(
        "after",
        nargs="?",
        metavar="SLIMMED",
        help="the slimmed wheel; without it, slimify works out the size itself",
    )
    parser.add_argument(
        "--format",
        choices=["markdown", "json"],
        default="markdown",
        help="Markdown for a README (the default), or JSON for a shields.io endpoint",
    )
    parser.add_argument(
        "-o", "--output", metavar="FILE", help="write the badge to a file"
    )


def _add_wheels(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("wheels", nargs="*", metavar="WHEEL", help="a `.whl` file")
    parser.add_argument(
        "--build",
        action="store_true",
        help="build the wheel of the project in the current directory, and use that",
    )


def _add_command(parser: argparse.ArgumentParser, condition: str = "") -> None:
    parser.add_argument(
        "--command",
        metavar="COMMAND",
        # `command` is already the command of slimify itself.
        dest="test_command",
        help=f"{condition}a command that has to succeed too, such as `pytest -x`; "
        "it imports the package from the wheel",
    )


def _add_extras(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--extras",
        metavar="NAMES",
        help="count the dependencies of these extras too, separated by commas",
    )


def _add_output_options(
    parser: argparse.ArgumentParser,
    show_all: str = f"list every file, not only the {SHOWN_PER_CATEGORY} largest of "
    "each kind",
) -> argparse._MutuallyExclusiveGroup:
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--all", action="store_true", help=show_all)
    output.add_argument(
        "--json", action="store_true", help="print the full report as JSON"
    )
    return output
