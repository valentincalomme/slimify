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
    Container,
    Generator,
    Iterable,
    Mapping,
    Sequence,
)
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TypeVar

from slimify import __version__
from slimify._as_json import (
    comparison_as_dict,
    diagnosis_as_dict,
    history_as_dict,
    inspection_as_dict,
    slimming_as_dict,
)
from slimify._as_text import (
    MESSAGE_LENGTH,
    advice_section,
    comparison_as_text,
    count_files,
    dependencies_section,
    describe_item,
    diagnosis_as_text,
    history_as_text,
    inspection_as_markdown,
    inspection_as_text,
    makeup_section,
    shorten_list,
    slimming_as_markdown,
    slimming_as_text,
    verification_as_text,
)
from slimify._build import BuildError, build_wheel
from slimify._config import format_settings
from slimify._log import redact
from slimify._options import build_parser
from slimify._skill import SkillError, find_outdated, write_skill
from slimify._terminal import (
    ProgressLine,
    bold,
    green,
    is_terminal,
    printable,
    red,
    show,
    yellow,
)
from slimify.badge import badge_json, badge_markdown
from slimify.chart import draw_history
from slimify.comments import find_comments
from slimify.comparison import compare_wheels
from slimify.dependencies import (
    DependencyError,
    download_wheel,
    install_dependencies,
    measure_dependencies,
)
from slimify.diagnosis import (
    DiagnosisError,
    Need,
    diagnose_wheel,
)
from slimify.history import History, measure_history
from slimify.inspection import (
    InvalidWheelError,
    Report,
    inspect_wheel,
)
from slimify.makeup import measure_wheel
from slimify.settings import (
    KEYS,
    Settings,
    SettingsError,
    find_config_files,
    format_size,
    load_settings,
)
from slimify.slimming import SlimReport, slim_wheel
from slimify.verification import Verification, VerificationError, verify_wheel

Result = TypeVar("Result")

_LOG = logging.getLogger(__name__)

ISSUES = "https://github.com/valentincalomme/slimify/issues"

# Something outside slimify went wrong, so the message alone may not explain it.
NEEDS_LOG = (BuildError, DependencyError, DiagnosisError, VerificationError)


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
        # Not every command has settings, and with --config nothing is searched.
        if getattr(options, "config", "") is None:
            _warn_ignored_files()
        return COMMANDS[options.command](options, settings)
    except (
        SettingsError,
        InvalidWheelError,
        BuildError,
        DiagnosisError,
        DependencyError,
        VerificationError,
        SkillError,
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
        print(
            json.dumps(list(itertools.starmap(inspection_as_dict, reports)), indent=2)
        )
    elif options.markdown and reports:
        print("\n\n".join(itertools.starmap(inspection_as_markdown, reports)))
    elif reports:
        texts = [
            inspection_as_text(*report, show_all=options.all) for report in reports
        ]
        show("\n\n".join(texts), sys.stdout)
    if not code:
        _warn_unmatched([report for report, *_ in reports], settings)
    return code


@contextmanager
def _show_progress() -> Generator[ProgressLine | None]:
    """Show how far slimify is, if someone is looking and there is no log to look at."""
    if _LOG.isEnabledFor(logging.DEBUG) or not is_terminal(sys.stderr):
        yield None
        return
    with ProgressLine(sys.stderr) as line:
        yield line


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
            with _show_progress():
                wheel = download_wheel(
                    package, Path(directory), index_url=settings.index_url
                )
        else:
            with _show_progress():
                wheel = build_wheel(Path.cwd(), Path(directory))
        yield [str(wheel)]


def _slim(options: argparse.Namespace, settings: Settings) -> int:
    if options.test_command is not None and not options.verify:
        msg = "--command only makes sense with --verify"
        raise SettingsError(msg)

    def slim(wheel: str) -> tuple[SlimReport, Verification | None]:
        directory = _find_destination(wheel, options)
        verification = None
        if options.verify:
            verification = _try_out(wheel, settings, options.test_command)
        if verification is not None and not verification.passed:
            directory = None
        return slim_wheel(wheel, directory, settings), verification

    results, code = _for_each_wheel(options.wheels, slim)
    _show_slimming(results, options)
    for report, verification in results:
        if verification is not None and not verification.passed:
            code = max(code, _explain_failure(report.wheel, verification))
    if not code:
        _warn_unmatched([report for report, _ in results], settings)
    return code


def _show_slimming(
    results: Collection[tuple[SlimReport, Verification | None]],
    options: argparse.Namespace,
) -> None:
    if options.json:
        print(json.dumps(list(itertools.starmap(slimming_as_dict, results)), indent=2))
    elif results:
        texts = [slimming_as_text(*result, show_all=options.all) for result in results]
        show("\n\n".join(texts), sys.stdout)
    # The size of a wheel that may be broken would look as if there is such a wheel.
    reports = [report for report, tried in results if tried is None or tried.passed]
    if options.summary is not None and reports:
        with Path(options.summary).open("a", encoding="utf-8") as file:
            file.write(f"{slimming_as_markdown(reports)}\n\n")


def _find_destination(wheel: str, options: argparse.Namespace) -> Path | None:
    """Return the directory for the smaller wheel, or None for a dry run."""
    if options.output is None:
        return None if options.dry_run else Path(wheel).parent
    if Path(options.output).resolve() == Path(wheel).parent.resolve():
        msg = "the output would replace it, use --in-place if you want that"
        raise SettingsError(msg)
    return Path(options.output)


def _explain_failure(wheel: Path, verification: Verification) -> int:
    """Return the exit code, and say what is wrong if the report doesn't."""
    if verification.conclusive:
        return 1
    msg = f"{wheel}: nothing could be compared, so it was not written"
    return _fail(msg, needs_log=True)


def _try_out(wheel: str, settings: Settings, command: str | None) -> Verification:
    """Compare a wheel with a smaller copy that only exists for a moment."""
    with TemporaryDirectory(prefix="slimify-", ignore_cleanup_errors=True) as directory:
        dependencies = Path(directory, "dependencies")
        install_dependencies(wheel, dependencies, index_url=settings.index_url)
        # Slimming the same wheel twice gives the same file, so what is written
        # afterwards is what was compared here.
        smaller = Path(directory, "slimmed")
        slim_wheel(wheel, smaller, settings)
        return verify_wheel(wheel, smaller / Path(wheel).name, dependencies, command)


def _check(options: argparse.Namespace, settings: Settings) -> int:
    has_total = settings.max_total_size is not None
    extras = _read_extras(options, "--max-total-size", needed=has_total)

    def check(wheel: str) -> tuple[Report | SlimReport, str, bool]:
        if not options.slim:
            return _check_wheel(wheel, settings, extras, show_all=options.all)
        with TemporaryDirectory(prefix="slimify-") as directory:
            slimmed = slim_wheel(wheel, directory, settings)
            smaller = str(Path(directory, Path(wheel).name))
            _, text, passed = _check_wheel(
                smaller, settings, extras, show_all=options.all, note=" after slimming"
            )
        # This one knows which patterns match a file that is gone now.
        return slimmed, text, passed

    with _find_wheels(options, settings) as wheels:
        results, code = _for_each_wheel(wheels, check)
    for _, text, _ in results:
        show(text, sys.stdout)
    if not code:
        # In a wheel that was slimmed before, what had to be removed is gone.
        reports = [report for report, *_ in results]
        leave_out = () if options.slim else {"remove"}
        _warn_unmatched(reports, settings, leave_out)
    return code or int(not all(passed for *_, passed in results))


def _check_wheel(
    wheel: str,
    settings: Settings,
    extras: Iterable[str],
    *,
    show_all: bool,
    note: str = "",
) -> tuple[Report, str, bool]:
    """Return what is in the wheel, what to print about it, and whether it passes."""
    report = inspect_wheel(wheel, settings)
    problems: list[str] = []
    details: list[str] = []
    size = f"{format_size(report.size)}{note}"
    if settings.max_size is not None and report.size > settings.max_size:
        limit = format_size(settings.max_size)
        excess = format_size(report.size - settings.max_size)
        problems.append(f"{excess} over the limit of {limit}")
        makeup = measure_wheel(wheel, settings)
        details = ["", *makeup_section(makeup, show_all=show_all)]
    if settings.max_total_size is not None:
        included = settings.include_dependencies
        excluded = settings.exclude_dependencies
        dependencies = measure_dependencies(
            wheel, extras, included, excluded, index_url=settings.index_url
        )
        total = report.size + dependencies.counted_size
        some = len(dependencies.counted) < len(dependencies.packages)
        which = "the dependencies that count" if some else "dependencies"
        size = f"{size}, {format_size(total)} with {which}"
        if total > settings.max_total_size:
            limit = format_size(settings.max_total_size)
            excess = format_size(total - settings.max_total_size)
            problems.append(f"{excess} over the total limit of {limit}")
            section = dependencies_section(dependencies, report.size, show_all=False)
            details += ["", *section]
        if missing := dependencies.missing([*included, *excluded]):
            names = printable(", ".join(missing))
            details += ["", f"Not among the dependencies here: {names}"]
    if report.flagged:
        count, savings = count_files(report.flagged), format_size(report.savings)
        problems.append(f"{count} to remove ({savings})")
        # With --build, the wheel is gone afterwards, so nobody can look for them.
        files = [file.path for file in report.flagged]
        details += ["", bold("Unnecessary files:")]
        details += shorten_list(files, show_all=show_all)
    if report.advice is not None:
        details += ["", *advice_section(report.advice, show_all=show_all)]
    if settings.forbids_comments:
        found, sections = _check_comments(wheel, settings, show_all=show_all)
        problems += found
        details += sections
    name = f"{bold(printable(report.wheel.name))} ({size})"
    result = red("; ".join(problems)) if problems else green("ok")
    lines = [f"{name}: {result}", *details]
    return report, "\n".join(lines), not problems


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
        details += ["", bold("Comments:"), *shorten_list(entries, show_all=show_all)]
    if report.unreadable:
        # Passing would suggest that there is nothing in them.
        problems.append(f"{count_files(report.unreadable)} that can't be searched")
        details += ["", bold("This Python version can't read:")]
        details += shorten_list(report.unreadable, show_all=show_all)
    return problems, details


def _verify(options: argparse.Namespace, _: Settings) -> int:
    before, after = _expand_one(options.before), _expand_one(options.after)
    with _show_progress():
        result = verify_wheel(before, after, command=options.test_command)
    show(verification_as_text(result), sys.stdout)
    if not result.conclusive:
        msg = "nothing could be compared, are the dependencies installed?"
        return _fail(msg, needs_log=True)
    return 0 if result.passed else 1


def _compare(options: argparse.Namespace, settings: Settings) -> int:
    given = [_expand_one(pattern) for pattern in options.wheels]
    if len(given) != 2 - options.build - (options.package is not None):
        msg = (
            "give an old and a new wheel. --package can download the old one, and "
            "--build can build the new one"
        )
        raise SettingsError(msg)
    with TemporaryDirectory(prefix="slimify-") as directory, _show_progress():
        if options.package is not None:
            old = Path(directory, "old")
            index_url = settings.index_url
            given.insert(
                0, str(download_wheel(options.package, old, index_url=index_url))
            )
        if options.build:
            given.append(str(build_wheel(Path.cwd(), Path(directory, "new"))))
        before, after = given
        comparison = compare_wheels(before, after, settings)
    if options.json:
        print(json.dumps(comparison_as_dict(comparison), indent=2))
    else:
        show(comparison_as_text(comparison, show_all=options.all), sys.stdout)
    return 0


def _history(options: argparse.Namespace, settings: Settings) -> int:
    chart = None if options.output is None else Path(options.output)
    if chart is not None and chart.suffix != ".svg":
        msg = f"the chart is an SVG image, so end its name in .svg, not {chart.name}"
        raise SettingsError(msg)
    with _show_progress():
        history = measure_history(options.package, settings, limit=options.limit)
    if options.json:
        print(json.dumps(history_as_dict(history), indent=2))
    else:
        show(history_as_text(history), sys.stdout)
    if chart is not None:
        chart.write_text(draw_history(history), encoding="utf-8")
    _warn_unmatched([history], settings)
    return 0


def _diagnose(options: argparse.Namespace, settings: Settings) -> int:
    wheel = _expand_one(options.wheel)
    if options.output is not None:
        directory = Path(wheel).parent
        if Path(options.output).resolve() == directory.resolve():
            msg = "the output would replace the wheel, choose another directory"
            raise SettingsError(msg)

    with _show_progress() as line:

        def show_need(need: Need) -> None:
            if line is not None:
                line.write(f"{bold('Needed:')} {printable(describe_item(need.item))}")

        diagnosis = diagnose_wheel(
            wheel, options.output, settings, options.test_command, on_need=show_need
        )
    if options.json:
        print(json.dumps(diagnosis_as_dict(diagnosis), indent=2))
    else:
        show(diagnosis_as_text(diagnosis, show_all=options.all), sys.stdout)
    return 0


def _config(_: argparse.Namespace, settings: Settings) -> int:
    print(format_settings(settings))
    return 0


def _skill(options: argparse.Namespace, _: Settings) -> int:
    if options.check:
        outdated = find_outdated(Path())
        for path in outdated:
            print(f"{path} is missing or outdated")
        if outdated:
            print("Run `slimify skill` to write the instructions again")
        else:
            print("The instructions are up to date")
        return 1 if outdated else 0
    for path in write_skill(Path()):
        print(f"Written to {path}")
    return 0


def _badge(options: argparse.Namespace, settings: Settings) -> int:
    before = _expand_one(options.before)
    if options.after is None:
        with _show_progress():
            report = slim_wheel(before, None, settings)
        size, new_size = report.size, report.new_size
    else:
        size = inspect_wheel(before).size
        new_size = inspect_wheel(_expand_one(options.after)).size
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


def _expand_one(pattern: str) -> str:
    """Return the only file that matches, for a command where each wheel has a role."""
    wheel, *others = _expand(pattern)
    if others:
        msg = f"{pattern} matches {len(others) + 1} files, choose one wheel"
        raise SettingsError(msg)
    return wheel


def _for_each_wheel(
    wheels: Iterable[str], action: Callable[[str], Result]
) -> tuple[list[Result], int]:
    """Go on after a wheel that can't be read, and return the exit code too."""
    results: list[Result] = []
    code = 0
    for wheel in [path for given in wheels for path in _expand(given)]:
        try:
            with _show_progress():
                results.append(action(wheel))
        except (
            InvalidWheelError,
            SettingsError,
            DependencyError,
            VerificationError,
            OSError,
        ) as error:
            reason = error.strerror if isinstance(error, OSError) else None
            needs_log = isinstance(error, NEEDS_LOG)
            message = f"{wheel}: {reason or error}"
            code = _fail(message, error, needs_log=needs_log)
    return results, code


def _warn_unmatched(
    reports: Sequence[Report | SlimReport | History],
    settings: Settings,
    leave_out: Container[str] = (),
) -> None:
    """Name the patterns that match nothing in any of the wheels.

    One that only matches in some of them is fine, such as a file for Windows. So don't
    call this if a wheel can't be read, because nobody knows what is in that one.
    """
    # The same settings apply to all wheels, so every report has the same order.
    for found in reports[0].unmatched:
        if found.setting in leave_out:
            continue
        if all(found in report.unmatched for report in reports):
            message = (
                f"{found.setting}: {found.pattern!r} matches no file in the package "
                f"(from {settings.origins[found.setting]})"
            )
            _warn(message)


def _warn_ignored_files() -> None:
    """Name the settings files that do nothing, because only the first one counts."""
    used, *ignored = find_config_files() or [""]
    if ignored:
        _warn(f"settings come from {used}, so these are ignored: {', '.join(ignored)}")


def _warn(message: str) -> None:
    show(f"{bold('slimify:')} {yellow('warning:')} {_safe_lines(message)}", sys.stderr)


def _fail(
    message: str, error: Exception | None = None, *, needs_log: bool = False
) -> int:
    show(f"{bold(red('slimify:'))} {_safe_lines(message)}", sys.stderr)
    if error is not None:
        _LOG.debug("the error came from here", exc_info=error)
    if needs_log and not _LOG.isEnabledFor(logging.DEBUG):
        show("Add --verbose to see what slimify did.", sys.stderr)
    return 2


def _safe_lines(text: str) -> str:
    """Hide passwords and escape control characters, but keep the lines.

    Every line after the first gets a mark. It shows what belongs together, and
    GitHub Actions would take a line that starts with `::` for a command.
    """
    return "\n  | ".join(map(printable, redact(text).splitlines()))


COMMANDS: Mapping[str, Callable[[argparse.Namespace, Settings], int]] = {
    "inspect": _inspect,
    "slim": _slim,
    "check": _check,
    "compare": _compare,
    "history": _history,
    "verify": _verify,
    "diagnose": _diagnose,
    "badge": _badge,
    "config": _config,
    "skill": _skill,
}
