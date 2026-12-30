"""The command line interface."""

import argparse
import glob
import itertools
import json
import logging
import os
import platform
import sys
import textwrap
from collections.abc import (
    Callable,
    Collection,
    Generator,
    Iterable,
    Sequence,
    Sized,
)
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TypeVar

from slimify import __version__
from slimify._build import BuildError, build_wheel
from slimify._config import format_settings
from slimify._log import redact
from slimify.badge import badge_json, badge_markdown
from slimify.comments import find_comments
from slimify.dependencies import (
    Dependencies,
    DependencyError,
    Package,
    download_wheel,
    measure_dependencies,
)
from slimify.diagnosis import (
    Diagnosis,
    DiagnosisError,
    Need,
    Problem,
    diagnose_wheel,
)
from slimify.inspection import (
    Category,
    FlaggedFile,
    InvalidWheelError,
    Report,
    inspect_wheel,
)
from slimify.makeup import Kind, Makeup, measure_wheel
from slimify.settings import (
    KEYS,
    Comments,
    Docstrings,
    Settings,
    SettingsError,
    load_settings,
)
from slimify.slimming import COMMENTS, Item, SlimReport, slim_wheel
from slimify.verification import verify_wheel

Result = TypeVar("Result")

_LOG = logging.getLogger(__name__)

SHOWN_PER_CATEGORY = 10
KILOBYTE = 1000
MESSAGE_LENGTH = 200
ISSUES = "https://github.com/valentincalomme/slimify/issues"

# Something outside slimify went wrong, so the message alone may not explain it.
NEEDS_LOG = (BuildError, DependencyError, DiagnosisError)

KIND_TITLES = {
    Kind.CODE: "Code",
    Kind.COMMENTS: "Comments",
    Kind.DOCSTRINGS: "Docstrings",
    Kind.STUBS: "Type stubs",
    Kind.COMPILED: "Compiled code",
    Kind.DATA: "Other files",
    Kind.METADATA: "Metadata",
}
TITLES = {
    Category.TESTS: "Tests",
    Category.DOCS: "Documentation, examples and benchmarks",
    Category.SOURCES: "Sources of compiled code",
    Category.BYTECODE: "Bytecode",
    Category.LEFTOVERS: "Development leftovers",
    Category.CHOSEN: "Files you chose to remove",
}


def main(argv: Iterable[str] | None = None) -> int:
    """Run the command line interface and return the exit code."""
    options = build_parser().parse_args(argv)
    with _log_to_stderr(verbose=options.verbose or _is_on("SLIMIFY_VERBOSE")):
        _LOG.debug("slimify %s, Python %s", __version__, sys.version)
        _LOG.debug("%s, %s", platform.platform(), sys.executable)
        _LOG.debug("arguments: %s", sys.argv[1:] if argv is None else argv)
        _LOG.debug("directory: %s", Path.cwd())
        return _run(options)


def _run(options: argparse.Namespace) -> int:
    given = {
        key: getattr(options, name, None)
        for key, name in KEYS.items()
        if getattr(options, name, None) is not None
    }
    try:
        settings = load_settings(given, config=getattr(options, "config", None))
        return int(options.run(options, settings))
    except (
        SettingsError,
        InvalidWheelError,
        BuildError,
        DiagnosisError,
        DependencyError,
    ) as error:
        return _fail(str(error), error, needs_log=isinstance(error, NEEDS_LOG))
    except OSError as error:
        name = f"{error.filename}: " if error.filename else ""
        return _fail(f"{name}{error.strerror or error}", error)
    # Without this, Python would exit with 1, which means that a wheel fails a check.
    # ruff: ignore[catch-exception-or-base-exception]
    except Exception as error:
        _LOG.exception("this is where it went wrong")
        return _fail(
            f"unexpected {type(error).__name__}, which is a bug in slimify. Please "
            f"report it at {ISSUES} with what is printed here."
        )


def _is_on(variable: str) -> bool:
    """Tell whether a variable is set, where 0 and false mean that it is off."""
    return os.environ.get(variable, "").lower() not in {"", "0", "false"}


@contextmanager
def _log_to_stderr(*, verbose: bool) -> Generator[None]:
    """Print the log while slimify runs, or only what is an error."""
    logger = logging.getLogger("slimify")
    handler = logging.StreamHandler()
    handler.setFormatter(_LogFormatter("[%(relativeCreated)6d ms] %(message)s"))
    level = logger.level
    logger.setLevel(logging.DEBUG if verbose else logging.ERROR)
    logger.addHandler(handler)
    try:
        yield
    finally:
        logger.removeHandler(handler)
        logger.setLevel(level)


class _LogFormatter(logging.Formatter):
    """Makes the log safe to show, whatever a wheel or another program put in it."""

    def format(self, record: logging.LogRecord) -> str:
        """Return the text of a message, with its traceback if it has one."""
        return _safe_lines(super().format(record))


def build_parser() -> argparse.ArgumentParser:
    """Describe the commands and their options."""
    parser = argparse.ArgumentParser(
        prog="slimify",
        description="Keep Python wheels tidy and small.",
        epilog="A pattern such as `dist/*.whl` works for wheels, also on Windows. The "
        "exit code is 0 when a command succeeds, and 2 when something is wrong, such "
        "as a file that can't be read. `check` and `verify` use 1 when a wheel fails.",
    )
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)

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
        help="read settings from this file, instead of `slimify.toml`, "
        "`.slimify.toml` or `pyproject.toml` in the current directory",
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
        parents=[code],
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

    verify = commands.add_parser(
        "verify",
        parents=[common],
        help="import every module of two wheels and compare the results",
        description="Import every module that both wheels have, and exit with 1 if "
        "one stops working or loses a name. This runs the code of the package, so its "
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
        help="make a badge that shows how much smaller a wheel is",
        description="Print a badge that shows how much smaller a wheel is.",
    )
    _set_up_badge(badge)

    config = commands.add_parser(
        "config",
        parents=[code, limits, lookup],
        help="show which settings are used, and where they come from",
        description="Print every setting with its value, and the option, variable or "
        "file that it comes from. This has the format of `slimify.toml`, so someone "
        "else can use the same settings. Only the server of an address is shown, "
        "because the rest can hold a password. To see the settings of another command, "
        "give its options for settings to this one.",
    )
    config.set_defaults(run=_config)

    return parser


def _set_up_inspect(parser: argparse.ArgumentParser) -> None:
    parser.set_defaults(run=_inspect)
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
    parser.set_defaults(run=_slim)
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
    _add_output_options(parser)


def _set_up_check(parser: argparse.ArgumentParser) -> None:
    parser.set_defaults(run=_check)
    _add_wheels(parser)
    parser.add_argument("--all", action="store_true", help="list every comment found")
    _add_extras(parser)


def _set_up_verify(parser: argparse.ArgumentParser) -> None:
    parser.set_defaults(run=_verify)
    parser.add_argument("before", metavar="BEFORE", help="the original wheel")
    parser.add_argument("after", metavar="AFTER", help="the slimmed wheel")


def _set_up_diagnose(parser: argparse.ArgumentParser) -> None:
    parser.set_defaults(run=_diagnose)
    parser.add_argument("wheel", metavar="WHEEL", help="a `.whl` file")
    parser.add_argument(
        "--command",
        metavar="COMMAND",
        dest="test_command",
        help="a command that has to succeed too, such as `pytest -x`; "
        "it imports the package from the wheel",
    )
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
    parser.set_defaults(run=_badge)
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


def _inspect(options: argparse.Namespace, settings: Settings) -> int:
    extras = _read_extras(options, "--dependencies", needed=options.dependencies)
    with _find_wheels(options, settings) as wheels:
        reports, code = _for_each_wheel(
            wheels,
            lambda wheel: (
                inspect_wheel(wheel, settings),
                measure_wheel(wheel, settings),
                measure_dependencies(wheel, extras, index_url=settings.index_url)
                if options.dependencies
                else None,
            ),
        )
    if options.json:
        print(json.dumps(list(itertools.starmap(_as_dict, reports)), indent=2))
    elif options.markdown and reports:
        print("\n\n".join(itertools.starmap(_as_markdown, reports)))
    elif reports:
        texts = [_as_text(*report, show_all=options.all) for report in reports]
        print("\n\n".join(texts))
    return code


def _read_extras(options: argparse.Namespace, other: str, *, needed: bool) -> list[str]:
    if options.extras and not needed:
        msg = f"--extras only makes sense with {other}"
        raise SettingsError(msg)
    return [e.strip() for e in (options.extras or "").split(",") if e.strip()]


@contextmanager
def _find_wheels(
    options: argparse.Namespace, settings: Settings
) -> Generator[list[str]]:
    """Return the wheels that were given, or make one that is removed afterwards."""
    package = getattr(options, "package", None)
    if [bool(options.wheels), options.build, package is not None].count(True) != 1:
        msg = "give the wheels to look at, or --build to build one"
        if "package" in options:
            msg = f"{msg}, or --package to download one"
        raise SettingsError(msg)
    if options.wheels:
        yield options.wheels
        return
    with TemporaryDirectory(prefix="slimify-") as directory:
        if package is not None:
            index_url = settings.index_url
            yield [str(download_wheel(package, Path(directory), index_url=index_url))]
            return
        yield [str(build_wheel(Path.cwd(), Path(directory)))]


def _slim(options: argparse.Namespace, settings: Settings) -> int:
    def slim(wheel: str) -> SlimReport:
        if options.dry_run:
            return slim_wheel(wheel, None, settings)
        directory = Path(wheel).parent
        if options.output is not None:
            if Path(options.output).resolve() == directory.resolve():
                msg = "the output would replace it, use --in-place if you want that"
                raise SettingsError(msg)
            directory = Path(options.output)
        return slim_wheel(wheel, directory, settings)

    reports, code = _for_each_wheel(options.wheels, slim)
    if options.json:
        print(json.dumps([_slim_as_dict(report) for report in reports], indent=2))
    elif reports:
        texts = [_slim_as_text(report, show_all=options.all) for report in reports]
        print("\n\n".join(texts))
    return code


def _check(options: argparse.Namespace, settings: Settings) -> int:
    has_total = settings.max_total_size is not None
    extras = _read_extras(options, "--max-total-size", needed=has_total)
    with _find_wheels(options, settings) as wheels:
        results, code = _for_each_wheel(
            wheels,
            lambda wheel: _check_wheel(wheel, settings, extras, show_all=options.all),
        )
    for text, passed in results:
        print(text)
        code = code or int(not passed)
    return code


def _check_wheel(
    wheel: str, settings: Settings, extras: Iterable[str], *, show_all: bool
) -> tuple[str, bool]:
    report = inspect_wheel(wheel, settings)
    problems: list[str] = []
    details: list[str] = []
    size = _format_size(report.size)
    if settings.max_size is not None and report.size > settings.max_size:
        limit = _format_size(settings.max_size)
        excess = _format_size(report.size - settings.max_size)
        problems.append(f"{excess} over the limit of {limit}")
        details = ["", *_makeup_section(measure_wheel(wheel, settings))]
    if settings.max_total_size is not None:
        included = settings.include_dependencies
        excluded = settings.exclude_dependencies
        dependencies = measure_dependencies(
            wheel, extras, included, excluded, index_url=settings.index_url
        )
        total = report.size + dependencies.counted_size
        some = len(dependencies.counted) < len(dependencies.packages)
        which = "the dependencies that count" if some else "dependencies"
        size = f"{size}, {_format_size(total)} with {which}"
        if total > settings.max_total_size:
            limit = _format_size(settings.max_total_size)
            excess = _format_size(total - settings.max_total_size)
            problems.append(f"{excess} over the total limit of {limit}")
            section = _dependencies_section(dependencies, report.size, show_all=False)
            details += ["", *section]
        if missing := dependencies.missing([*included, *excluded]):
            names = _printable(", ".join(missing))
            details += ["", f"Not among the dependencies here: {names}"]
    if report.flagged:
        count, savings = _count(report.flagged), _format_size(report.savings)
        problems.append(f"{count} to remove ({savings}), see slimify inspect")
    if settings.forbids_comments:
        found, sections = _check_comments(wheel, settings, show_all=show_all)
        problems += found
        details += sections
    name = f"{_printable(report.wheel.name)} ({size})"
    lines = [f"{name}: {'; '.join(problems) or 'ok'}", *details]
    return "\n".join(lines), not problems


def _check_comments(
    wheel: str, settings: Settings, *, show_all: bool
) -> tuple[list[str], list[str]]:
    """Return what is wrong with the comments, and the lines that show them."""
    report = find_comments(wheel, settings)
    problems: list[str] = []
    details: list[str] = []
    if count := len(report.comments):
        problems.append(f"{count} forbidden comment{'' if count == 1 else 's'}")
        entries = [
            f"{c.path}:{c.line}  {textwrap.shorten(c.text, MESSAGE_LENGTH)}"
            for c in report.comments
        ]
        details += ["", "Comments:", *_shortened(entries, show_all=show_all)]
    if report.unreadable:
        # Passing would suggest that there is nothing in them.
        problems.append(f"{_count(report.unreadable)} that can't be searched")
        details += ["", "This Python version can't read:"]
        details += _shortened(report.unreadable, show_all=show_all)
    return problems, details


def _verify(options: argparse.Namespace, _: Settings) -> int:
    result = verify_wheel(options.before, options.after)
    for difference in result.differences:
        print(f"{difference.module}: {_printable(difference.problem)}")
    if result.not_importable:
        print(
            f"Not compared, because the original can't be imported here: "
            f"{', '.join(result.not_importable)}"
        )
    compared, different = len(result.compared), len(result.differences)
    print(f"Compared {compared} module{'' if compared == 1 else 's'}: ", end="")
    print(f"{different} changed." if different else "no differences.")
    if not compared:
        msg = "nothing could be compared, are the dependencies installed?"
        return _fail(msg, needs_log=True)
    return 1 if different else 0


def _diagnose(options: argparse.Namespace, settings: Settings) -> int:
    wheel, *others = _expand(options.wheel)
    if others:
        msg = f"{options.wheel} matches {len(others) + 1} files, choose one wheel"
        raise SettingsError(msg)
    if options.output is not None:
        directory = Path(wheel).parent
        if Path(options.output).resolve() == directory.resolve():
            msg = "the output would replace the wheel, choose another directory"
            raise SettingsError(msg)

    def show(need: Need) -> None:
        print(f"Needed: {_printable(_describe(need.item))}", file=sys.stderr)

    diagnosis = diagnose_wheel(
        wheel,
        options.output,
        settings,
        options.test_command,
        # A search can take minutes, so show that something happens.
        on_need=show if sys.stderr.isatty() else None,
    )
    if options.json:
        print(json.dumps(_diagnosis_as_dict(diagnosis), indent=2))
    else:
        print(_diagnosis_as_text(diagnosis, show_all=options.all))
    return 0


def _config(_: argparse.Namespace, settings: Settings) -> int:
    print(format_settings(settings))
    return 0


def _describe(item: Item) -> str:
    if item.line is None:
        return item.path
    if item.line == COMMENTS:
        return f"{item.path} (comments)"
    return f"{item.path}:{item.line} {item.name}"


def _diagnosis_as_text(diagnosis: Diagnosis, *, show_all: bool) -> str:
    report = diagnosis.report
    lines = [
        f"{_printable(report.wheel.name)} ({_format_size(report.size)})",
        "",
        f"Tried to remove {_count_items(diagnosis.tried)}.",
    ]
    # Everything that breaks at the same place can be solved there at once.
    groups: dict[object, list[Need]] = {}
    for need in diagnosis.needs:
        problem, item = need.problem, need.item
        kind = (item.line is None, item.line == COMMENTS)
        place = (problem.path, problem.line) if problem.path else problem.message
        groups.setdefault((kind, place), []).append(need)
    for needs in groups.values():
        lines += ["", *_need_section(needs, show_all=show_all)]

    lines.append("")
    if diagnosis.not_importable:
        lines += ["Not checked, because the original can't be imported here:"]
        lines += [*_shortened(diagnosis.not_importable, show_all=show_all), ""]
    if not diagnosis.needs:
        lines.append("Nothing breaks.")
    size = _format_size(report.new_size)
    rest = " without the rest" if diagnosis.needs else ""
    verb = "Would be" if report.output is None else "Now"
    lines.append(f"{verb} {size}{rest}, {report.savings_percent:.1f}% smaller.")
    if extra := report.new_size - diagnosis.size_without_needs:
        lines.append(f"What is needed takes {_format_size(extra)}.")
    if report.output is not None:
        lines.append(f"Written to {_printable(str(report.output))}")
    return "\n".join(lines)


def _need_section(needs: Sequence[Need], *, show_all: bool) -> list[str]:
    problem = needs[0].problem
    where = "The command"
    if problem.path is not None:
        where = f"{problem.path}:{problem.line}"
    elif problem.module is not None:
        where = f"import {problem.module}"
    lines = [f"{_printable(where)} needs {_count_items([n.item for n in needs])}:"]
    lines += _shortened([_describe(n.item) for n in needs], show_all=show_all)
    if problem.code:
        lines.append(f"Code: {_printable(problem.code)}")
    message = _printable(problem.message)
    if len(message) > MESSAGE_LENGTH and not show_all:
        message = f"{message[:MESSAGE_LENGTH]}..."
    return [*lines, f"Problem: {message}", f"Tip: {_tip(needs[0].item, problem)}"]


def _tip(item: Item, problem: Problem) -> str:
    if item.line is None:
        return "leave these files in with the keep setting, or stop using them."
    if item.line == COMMENTS:
        return (
            "it reads its own source, so put '# slimify: keep-comments' in these files."
        )
    if "NoneType" in problem.message:
        return (
            "allow for a missing docstring there, for example with "
            '`x.__doc__ or ""`. Python has none with the option -OO either.'
        )
    if problem.path is None and problem.module is None:
        return (
            "if only a test needs these docstrings, change the test. Otherwise move "
            "the text that is used to a constant."
        )
    return (
        "the text of these docstrings is used as data. Move that text to a constant "
        "or an argument, or skip this step when it is missing."
    )


def _count_items(items: Collection[Item]) -> str:
    counts = [
        (sum(i.line is None for i in items), "file"),
        (sum(bool(i.line) for i in items), "docstring"),
    ]
    parts = [f"{n:,} {name}{'' if n == 1 else 's'}" for n, name in counts if n]
    if comments := sum(i.line == COMMENTS for i in items):
        parts.append(f"the comments of {_count(range(comments))}")
    *most, last = parts or ["nothing"]
    return f"{', '.join(most)} and {last}" if most else last


def _diagnosis_as_dict(diagnosis: Diagnosis) -> dict[str, object]:
    report = diagnosis.report
    return {
        "wheel": str(report.wheel),
        "output": None if report.output is None else str(report.output),
        "size": report.size,
        "new_size": report.new_size,
        "savings_percent": round(report.savings_percent, 2),
        "size_without_needs": diagnosis.size_without_needs,
        "tried": len(diagnosis.tried),
        "not_importable": list(diagnosis.not_importable),
        "needs": [
            {
                "path": need.item.path,
                "kind": _item_kind(need.item),
                "line": need.item.line or None,
                "name": need.item.name or None,
                "problem": {
                    "message": need.problem.message,
                    "module": need.problem.module,
                    "path": need.problem.path,
                    "line": need.problem.line,
                    "code": need.problem.code or None,
                },
                "tip": _tip(need.item, need.problem),
            }
            for need in diagnosis.needs
        ],
    }


def _item_kind(item: Item) -> str:
    if item.line is None:
        return "file"
    return "comments" if item.line == COMMENTS else "docstring"


def _badge(options: argparse.Namespace, settings: Settings) -> int:
    if options.after is None:
        report = slim_wheel(options.before, None, settings)
        size, new_size = report.size, report.new_size
    else:
        size = inspect_wheel(options.before).size
        new_size = inspect_wheel(options.after).size
    make = badge_json if options.format == "json" else badge_markdown
    badge = make(size, new_size)
    if options.output is None:
        print(badge)
    else:
        Path(options.output).write_text(f"{badge}\n", encoding="utf-8")
    return 0


def _expand(pattern: str) -> list[str]:
    """Return the files that match, since not every shell expands dist/*.whl itself.

    Those on Windows don't, for example.
    """
    # Ruff prefers Path.glob, but that refuses absolute paths, and Python 3.11 and 3.12
    # raise an error for `**.whl` too.
    # ruff: ignore[glob]
    return glob.glob(pattern) or [pattern]


def _for_each_wheel(
    wheels: Iterable[str], action: Callable[[str], Result]
) -> tuple[list[Result], int]:
    """Go on after a wheel that can't be read, and return the exit code too."""
    results: list[Result] = []
    code = 0
    for wheel in [path for given in wheels for path in _expand(given)]:
        try:
            results.append(action(wheel))
        except (
            InvalidWheelError,
            SettingsError,
            DependencyError,
            OSError,
        ) as error:
            reason = error.strerror if isinstance(error, OSError) else None
            needs_log = isinstance(error, NEEDS_LOG)
            message = f"{wheel}: {reason or error}"
            code = _fail(message, error, needs_log=needs_log)
    return results, code


def _fail(
    message: str, error: Exception | None = None, *, needs_log: bool = False
) -> int:
    print(f"slimify: {_safe_lines(message)}", file=sys.stderr)
    if error is not None:
        _LOG.debug("the error came from here", exc_info=error)
    if needs_log and not _LOG.isEnabledFor(logging.DEBUG):
        print("Add --verbose to see what slimify did.", file=sys.stderr)
    return 2


def _safe_lines(text: str) -> str:
    """Hide passwords and escape control characters, but keep the lines.

    Every line after the first gets a mark. It shows what belongs together, and
    GitHub Actions would take a line that starts with `::` for a command.
    """
    return "\n  | ".join(map(_printable, redact(text).splitlines()))


def _as_dict(
    report: Report, makeup: Makeup, dependencies: Dependencies | None
) -> dict[str, object]:
    result = {
        "wheel": str(report.wheel),
        "size": report.size,
        "savings": report.savings,
        "savings_percent": round(report.savings_percent, 2),
        "flagged": [
            {
                "path": file.path,
                "category": file.category.value,
                "size": file.size,
                "savings": file.savings,
            }
            for file in report.flagged
        ],
        "in_use": list(report.in_use),
        "installed_size": makeup.installed_size,
        "parts": [
            {
                "kind": part.kind.value,
                "size": part.size,
                "installed_size": part.installed_size,
                "files": part.files,
            }
            for part in makeup.parts
        ],
        "largest": [
            {
                "path": file.path,
                "size": file.size,
                "installed_size": file.installed_size,
            }
            for file in makeup.largest
        ],
    }
    if dependencies is not None:
        result["dependencies"] = {
            "environment": dependencies.environment,
            "size": dependencies.size,
            "direct": [
                {
                    "name": direct.package.name,
                    "version": direct.package.version,
                    "total": direct.total,
                    "freed": direct.freed,
                    "freed_packages": direct.freed_packages,
                }
                for direct in dependencies.direct
            ],
            "packages": [
                {
                    "name": package.name,
                    "version": package.version,
                    "size": package.size,
                    "needed_by": list(package.needed_by),
                }
                for package in dependencies.packages
            ],
        }
    return result


def _slim_as_dict(report: SlimReport) -> dict[str, object]:
    return {
        "wheel": str(report.wheel),
        "output": None if report.output is None else str(report.output),
        "size": report.size,
        "new_size": report.new_size,
        "savings": report.savings,
        "savings_percent": round(report.savings_percent, 2),
        "removed": [
            {"path": file.path, "category": file.category.value, "size": file.size}
            for file in report.removed
        ],
        "changed": [
            {"path": file.path, "size": file.size, "new_size": file.new_size}
            for file in report.changed
        ],
        "skipped": [
            {"path": file.path, "reason": file.reason} for file in report.skipped
        ],
        "reads_docstrings": list(report.reads_docstrings),
    }


def _slim_as_text(report: SlimReport, *, show_all: bool) -> str:
    size, new_size = _format_size(report.size), _format_size(report.new_size)
    lines = [f"{_printable(report.wheel.name)} ({size})", ""]
    if report.removed:
        lines += [f"Removed {_count(report.removed)}:"]
        lines += _shortened([file.path for file in report.removed], show_all=show_all)
        lines += [""]
    if report.changed:
        saved = sum(file.size - file.new_size for file in report.changed)
        lines += [
            (
                f"Shortened {_count(report.changed)} by {_format_size(saved)} "
                "before compression."
            ),
            "",
        ]
    if report.skipped:
        lines += [f"Left {_count(report.skipped)} unchanged, to be safe:"]
        entries = [f"{file.path}: {file.reason}" for file in report.skipped]
        lines += [*_shortened(entries, show_all=show_all), ""]
    if report.reads_docstrings:
        lines += ["These files read docstrings, so compare the wheels with verify:"]
        lines += _shortened(report.reads_docstrings, show_all=show_all)
        lines += [""]

    if not report.savings:
        lines.append("Nothing to remove.")
    else:
        verb = "Would be" if report.output is None else "Now"
        lines.append(f"{verb} {new_size}, {report.savings_percent:.1f}% smaller.")
    if report.output is None:
        lines.append("This was a dry run, so nothing was written.")
    else:
        lines.append(f"Written to {_printable(str(report.output))}")
    return "\n".join(lines)


def _shortened(entries: Sequence[str], *, show_all: bool) -> list[str]:
    shown = entries if show_all else entries[:SHOWN_PER_CATEGORY]
    lines = [f"  {_printable(entry)}" for entry in shown]
    if hidden := len(entries) - len(shown):
        lines.append(f"  and {hidden} more (use --all to list them)")
    return lines


def _as_text(
    report: Report,
    makeup: Makeup,
    dependencies: Dependencies | None,
    *,
    show_all: bool,
) -> str:
    size, installed = _format_size(report.size), _format_size(makeup.installed_size)
    lines = [f"{_printable(report.wheel.name)} ({size}, {installed} installed)", ""]
    lines += [*_makeup_section(makeup), ""]
    if dependencies is not None:
        section = _dependencies_section(dependencies, report.size, show_all=show_all)
        lines += [*section, ""]
    for category, title in TITLES.items():
        files = [file for file in report.flagged if file.category is category]
        if files:
            lines += [*_section(title, files, show_all=show_all), ""]

    if report.in_use:
        lines += [
            (
                f"Not counted: {_count(report.in_use)} with such a name that the "
                "package itself seems to use."
            ),
            "",
        ]
    if report.flagged:
        lines.append(
            f"Without {_count(report.flagged)}, the wheel would be about "
            f"{_format_size(report.savings)} ({report.savings_percent:.1f}%) smaller."
        )
    else:
        lines.append("No unnecessary files found.")
    return "\n".join(lines)


def _makeup_section(makeup: Makeup) -> list[str]:
    lines = ["Made of:"]
    for part in makeup.parts:
        share = f"{100 * part.size / makeup.size:.1f}%"
        lines.append(f"  {_format_size(part.size):>9}  {share:>6}  {_title(part.kind)}")
    lines += ["", "Largest files:"]
    lines += [
        f"  {_format_size(file.size):>9}  {_printable(file.path)}"
        for file in makeup.largest
    ]
    return lines


def _dependencies_section(
    dependencies: Dependencies, size: int, *, show_all: bool
) -> list[str]:
    if not dependencies.packages:
        return [f"No dependencies, for {dependencies.environment}."]
    lines = [f"With {_dependencies_summary(dependencies, size)}."]
    if skipped := len(dependencies.packages) - len(dependencies.counted):
        counted = _format_size(size + dependencies.counted_size)
        lines.append(f"Without the {skipped} that you don't count, it is {counted}.")
    lines.append("")
    lines += ["  Brings in  Saves if dropped"]
    rows = [
        f"  {_format_size(d.total):>9}  {_format_size(d.freed):>16}  "
        f"{_name_package(d.package)}"
        for d in dependencies.direct
    ]
    lines += _limited(rows, show_all=show_all)
    lines += ["", "Largest packages:"]
    rows = [
        f"  {_format_size(package.size):>9}  {_name_package(package)}, "
        f"needed by {_printable(', '.join(package.needed_by))}"
        f"{'' if package in dependencies.counted else ' (not counted)'}"
        for package in dependencies.packages
    ]
    return [*lines, *_limited(rows, show_all=show_all)]


def _dependencies_summary(dependencies: Dependencies, size: int) -> str:
    count = len(dependencies.packages)
    return (
        f"{count} {'dependency' if count == 1 else 'dependencies'}, it is "
        f"{_format_size(size + dependencies.size)} to download "
        f"for {dependencies.environment}"
    )


def _name_package(package: Package) -> str:
    return _printable(f"{package.name} {package.version}")


def _limited(rows: Sequence[str], *, show_all: bool) -> list[str]:
    shown = rows if show_all else rows[:SHOWN_PER_CATEGORY]
    hidden = len(rows) - len(shown)
    return [*shown, *([f"  and {hidden} more (use --all)"] if hidden else [])]


def _as_markdown(
    report: Report, makeup: Makeup, dependencies: Dependencies | None
) -> str:
    size, installed = _format_size(report.size), _format_size(makeup.installed_size)
    lines = [
        f"### {_markdown_code(report.wheel.name)}",
        "",
        f"{size} to download, {installed} installed.",
        "",
        "| Made of | Download | Share | Installed |",
        "| --- | ---: | ---: | ---: |",
    ]
    lines += [
        f"| {_title(part.kind)} | {_format_size(part.size)} "
        f"| {100 * part.size / makeup.size:.1f}% "
        f"| {_format_size(part.installed_size)} |"
        for part in makeup.parts
    ]
    lines += ["", "| Largest files | Download |", "| --- | ---: |"]
    lines += [
        f"| {_markdown_code(file.path)} | {_format_size(file.size)} |"
        for file in makeup.largest
    ]
    if dependencies is not None and dependencies.packages:
        lines += [
            "",
            f"With {_dependencies_summary(dependencies, report.size)}.",
            "",
            "| Dependency | Brings in | Saves if dropped |",
            "| --- | ---: | ---: |",
        ]
        lines += [
            f"| {_markdown_code(_name_package(direct.package))} "
            f"| {_format_size(direct.total)} | {_format_size(direct.freed)} |"
            for direct in dependencies.direct
        ]
    if report.flagged:
        lines += [
            "",
            (
                f"Without {_count(report.flagged)} that look unnecessary, it would be "
                f"about {report.savings_percent:.1f}% smaller."
            ),
        ]
    return "\n".join(lines)


def _markdown_code(text: str) -> str:
    """Show a name from a wheel as it is, so that it can't add its own Markdown."""
    text = _printable(text).replace("`", "'").replace("|", "\\|")
    return f"`{text}`"


def _title(kind: Kind | Category) -> str:
    if isinstance(kind, Category):
        return f"{TITLES[kind]} (unnecessary)"
    return KIND_TITLES[kind]


def _section(title: str, files: Sequence[FlaggedFile], *, show_all: bool) -> list[str]:
    shown = files if show_all else files[:SHOWN_PER_CATEGORY]
    total = _format_size(sum(file.savings for file in files))
    lines = [f"{title}: {_count(files)}, {total}"]
    lines += [f"  {_format_size(f.savings):>9}  {_printable(f.path)}" for f in shown]
    if hidden := files[len(shown) :]:
        size = _format_size(sum(file.savings for file in hidden))
        lines.append(f"  {size:>9}  in {len(hidden)} more (use --all to list them)")
    return lines


def _count(files: Sized) -> str:
    return f"{len(files)} file{'' if len(files) == 1 else 's'}"


def _format_size(size: int) -> str:
    """Format a number of bytes, in the decimal units that PyPI uses.

    >>> _format_size(999), _format_size(17_710_292)
    ('999 B', '17.7 MB')
    """
    if size < KILOBYTE:
        return f"{size} B"
    value = size / KILOBYTE
    for unit in ("kB", "MB"):
        if round(value, 1) < KILOBYTE:
            return f"{value:.1f} {unit}"
        value /= KILOBYTE
    return f"{value:.1f} GB"


def _printable(text: str) -> str:
    """Escape control characters, and characters that some terminals can't show."""
    return text.encode("unicode_escape").decode("ascii").replace("\\\\", "\\")
