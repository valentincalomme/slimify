"""Turns reports into the text and Markdown that people read."""

from collections.abc import Collection, Iterable, Sequence, Sized

from slimify._terminal import (
    bar,
    bold,
    cyan,
    dim,
    green,
    printable,
    red,
    yellow,
)
from slimify.comparison import Comparison
from slimify.dependencies import Dependencies, Package
from slimify.diagnosis import Diagnosis, Need, Problem
from slimify.history import History
from slimify.inspection import BuildAdvice, Category, FlaggedFile, Report
from slimify.makeup import Copies, FileWithSymbols, Kind, Makeup, NarrowerWheel
from slimify.settings import Code, format_size
from slimify.slimming import CODE, COMMENTS, Item, SlimReport
from slimify.verification import Verification

SHOWN_PER_CATEGORY = 10
MESSAGE_LENGTH = 200
# Below this share of the wheel, changing the build is hardly worth the trouble
WORTH_ADVICE = 0.01
COMPILED_GUIDE = "https://valentincalomme.github.io/slimify/guides/compiled/"
SYMBOLS_ADVICE = f"{COMPILED_GUIDE}#leave-out-symbols"
COPIES_ADVICE = f"{COMPILED_GUIDE}#keep-one-of-each-file"
NARROWER_ADVICE = (
    "https://valentincalomme.github.io/slimify/guides/concise/"
    "#publish-a-wheel-for-each-version-or-system"
)
AUTOMATIC_KINDS = {
    Code.OTHER_VERSIONS: "versions of Python",
    Code.OTHER_SYSTEMS: "systems",
}
# Room for a table, its key and the ten files that a list shows
SETTINGS_LINES = 14
BACKENDS_GUIDE = (
    "https://valentincalomme.github.io/slimify/guides/backends/"
    "#leave-tests-out-from-the-start"
)
BAR_WIDTH = 20
# What is left of 80 columns after the numbers in front of the bars, and a gap
ROOM_FOR_BARS = 57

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


def inspection_as_text(
    report: Report,
    makeup: Makeup,
    dependencies: Dependencies | None,
    *,
    show_all: bool,
) -> str:
    """Return what `slimify inspect` prints about one wheel."""
    size, installed = format_size(report.size), format_size(makeup.installed_size)
    name = bold(printable(report.wheel.name))
    lines = [f"{name} ({size}, {installed} installed)", ""]
    lines += [*makeup_section(makeup, show_all=show_all), ""]
    if dependencies is not None:
        section = dependencies_section(dependencies, report.size, show_all=show_all)
        lines += [*section, ""]
    for category, title in TITLES.items():
        files = [file for file in report.flagged if file.category is category]
        if files:
            lines += [*_section(title, files, show_all=show_all), ""]

    if report.in_use:
        lines += [
            (
                f"Not counted: {count_files(report.in_use)} with such a name that the "
                "package itself seems to use."
            ),
            "",
        ]
    if report.flagged:
        lines.append(
            f"Without {count_files(report.flagged)}, the wheel would be about "
            f"{_highlight_savings(report.savings, report.savings_percent)} smaller."
        )
    else:
        lines.append(green("No unnecessary files found."))
    if report.advice is not None:
        lines += ["", *advice_section(report.advice, show_all=show_all)]
    return "\n".join(lines)


def inspection_as_markdown(
    report: Report, makeup: Makeup, dependencies: Dependencies | None
) -> str:
    """Return the same as tables, for a page on GitHub."""
    size, installed = format_size(report.size), format_size(makeup.installed_size)
    lines = [
        f"### {_markdown_code(report.wheel.name)}",
        "",
        f"{size} to download, {installed} installed.",
        "",
        "| Made of | Download | Share | Installed |",
        "| --- | ---: | ---: | ---: |",
    ]
    lines += [
        f"| {_title(part.kind)} | {format_size(part.size)} "
        f"| {100 * part.size / makeup.size:.1f}% "
        f"| {format_size(part.installed_size)} |"
        for part in makeup.parts
    ]
    lines += ["", "| Largest files | Download |", "| --- | ---: |"]
    lines += [
        f"| {_markdown_code(file.path)} | {format_size(file.size)} |"
        for file in makeup.largest
    ]
    for title, found, page in (
        ("Symbols for debuggers", makeup.symbols, SYMBOLS_ADVICE),
        ("Copies of a file", makeup.copies, COPIES_ADVICE),
    ):
        if _worth_advice(found, makeup):
            size = sum(part.size for part in found)
            taken = f"{format_size(size)} ({size / makeup.size:.1%})"
            lines += ["", f"{title} take {taken}. [What to do about it]({page})"]
    if narrower := [n for n in makeup.narrower if _worth_narrowing(n, makeup)]:
        best = narrower[0]
        saved = f"{format_size(best.savings)} ({best.savings / makeup.size:.1%})"
        lines += ["", f"A wheel for only {best.target} could be {saved} smaller."]
        lines[-1] += f" [How to publish one]({NARROWER_ADVICE})"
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
            f"| {format_size(direct.total)} | {format_size(direct.freed)} |"
            for direct in dependencies.direct
        ]
    if report.flagged:
        lines += [
            "",
            (
                f"Without {count_files(report.flagged)} that look unnecessary, it "
                f"would be about {report.savings_percent:.1f}% smaller."
            ),
        ]
    if report.advice is not None and report.advice.settings is not None:
        lines += ["", "To leave this out of the build, add this to `pyproject.toml`:"]
        lines += ["", "```toml", report.advice.settings, "```"]
    return "\n".join(lines)


def advice_section(advice: BuildAdvice, *, show_all: bool) -> list[str]:
    """Return the lines that say how to leave files out of the build."""
    goal = "To leave this out of the build"
    if advice.settings is None:
        return [f"{goal}, see {BACKENDS_GUIDE}"]
    settings = advice.settings.splitlines()
    if len(settings) > SETTINGS_LINES and not show_all:
        # Half of a setting would be copied as if it were all of it.
        return [f"{goal}, use --all to show {len(settings)} lines of settings."]
    return [f"{goal}, add this to pyproject.toml:", "", *settings]


def slimming_as_text(
    report: SlimReport, verification: Verification | None, *, show_all: bool
) -> str:
    """Return what `slimify slim` prints about one wheel."""
    size, new_size = format_size(report.size), format_size(report.new_size)
    lines = [f"{bold(printable(report.wheel.name))} ({size})", ""]
    if report.removed:
        lines += [bold(f"Removed {count_files(report.removed)}:")]
        lines += shorten_list([file.path for file in report.removed], show_all=show_all)
        lines += [""]
    if report.changed:
        saved = sum(file.size - file.new_size for file in report.changed)
        lines += [
            (
                f"Shortened {count_files(report.changed)} by {format_size(saved)} "
                "before compression."
            ),
        ]
        lines += [*_explain_automatic(report), ""]
    if report.skipped:
        lines += [yellow(f"Left {count_files(report.skipped)} unchanged, to be safe:")]
        entries = [f"{file.path}: {file.reason}" for file in report.skipped]
        lines += [*shorten_list(entries, show_all=show_all), ""]
    if report.reads_docstrings:
        warning = "These files read docstrings, so compare the wheels with verify:"
        lines += [yellow(warning)]
        lines += shorten_list(report.reads_docstrings, show_all=show_all)
        lines += [""]

    if not report.removed and not report.changed:
        lines.append("Nothing to remove.")
    else:
        verb = "Would be" if report.output is None else "Now"
        difference = _describe_savings(report)
        if report.savings >= 0:
            difference = green(difference)
        lines.append(f"{verb} {new_size}, {difference}.")
    if verification is not None:
        lines.append(verification_as_text(verification))
    if verification is not None and not verification.passed:
        lines.append(
            red("Nothing was written, because the smaller wheel may be broken.")
        )
    elif report.output is None:
        lines.append("This was a dry run, so nothing was written.")
    else:
        lines.append(f"Written to {printable(str(report.output))}")
    return "\n".join(lines)


def _explain_automatic(report: SlimReport) -> list[str]:
    """Say why code can change, to those who didn't ask for that."""
    others = [name for k, name in AUTOMATIC_KINDS.items() if k in report.automatic]
    if not others:
        return []
    reason = "because the name of the wheel says where it runs"
    return [f"Code for other {' and '.join(others)} goes, {reason}."]


def slimming_as_markdown(reports: Iterable[SlimReport]) -> str:
    """Return how much smaller wheels became, as a table for a page on GitHub."""
    lines = ["| Wheel | Before | After | Difference |", "| --- | ---: | ---: | ---: |"]
    lines += [
        f"| {_markdown_code(report.wheel.name)} | {format_size(report.size)} "
        f"| {format_size(report.new_size)} | {_describe_savings(report)} |"
        for report in reports
    ]
    return "\n".join(lines)


def _describe_savings(report: SlimReport) -> str:
    # Another program can have compressed the original better than Python does.
    word = "smaller" if report.savings >= 0 else "larger"
    return f"{abs(report.savings_percent):.1f}% {word}"


def comparison_as_text(comparison: Comparison, *, show_all: bool) -> str:
    """Return what `slimify compare` prints."""
    before, after = comparison.before.name, comparison.after.name
    lines = [
        f"Old: {bold(printable(before))} ({format_size(comparison.size)})",
        f"New: {bold(printable(after))} ({format_size(comparison.new_size)})",
        "",
    ]
    if comparison.parts:
        lines += [bold("What changed in size:")]
        lines += [
            f"  {_growth_column(part.growth)}  {_title(part.kind)}"
            for part in comparison.parts
        ]
        lines += [""]
    if comparison.files:
        rows = []
        for file in comparison.files:
            note = " (new)" if file.size is None else ""
            note = " (removed)" if file.new_size is None else note
            rows.append(
                f"  {_growth_column(file.growth)}  {printable(file.path)}{note}"
            )
        lines += [bold("In these files:"), *_limited(rows, show_all=show_all), ""]
    growth = f"{format_size(abs(comparison.growth))}"
    percent = f"{abs(comparison.growth_percent):.1f}%"
    if comparison.growth > 0:
        lines.append(f"The new wheel is {yellow(f'{growth} ({percent}) larger')}.")
    elif comparison.growth < 0:
        lines.append(f"The new wheel is {green(f'{growth} ({percent}) smaller')}.")
    else:
        lines.append("Both wheels have the same size.")
    return "\n".join(lines)


def history_as_text(history: History) -> str:
    """Return what `slimify history` prints."""
    measured, first, last = history.releases, history.releases[0], history.releases[-1]
    count = f"{history.total} release{'' if history.total == 1 else 's'}"
    if len(measured) < history.total:
        count = f"{len(measured)} of {count}"
    width = max(len("Version"), *(len(release.version) for release in measured))
    lines = [
        f"{bold(printable(history.package))} ({count})",
        "",
        bold(f"{'Version':{width}}  Released     Published    Slimmed   Saved"),
    ]
    for release in measured:
        date = f"{release.released:%Y-%m-%d}" if release.released else "unknown"
        lines.append(
            f"{printable(release.version):{width}}  {date:10}  "
            f"{cyan(f'{format_size(release.size):>10}')} "
            f"{cyan(f'{format_size(release.new_size):>10}')}  "
            f"{release.savings_percent:5.1f}%"
        )
    if history.skipped:
        lines += ["", yellow("These can't be measured:")]
        lines += [f"  {printable(s.version)}: {s.reason}" for s in history.skipped]
    growth = last.size - first.size
    if growth:
        percent = f"{100 * abs(growth) / first.size:.1f}%"
        size = f"{format_size(abs(growth))} ({percent})"
        change = yellow(f"{size} larger") if growth > 0 else green(f"{size} smaller")
        versions = [printable(release.version) for release in (last, first)]
        lines += ["", f"The wheel of {versions[0]} is {change} than of {versions[1]}."]
    return "\n".join(lines)


def verification_as_text(verification: Verification) -> str:
    """Return what `slimify verify` prints."""
    lines = [
        f"{bold(difference.module)}: {red(printable(difference.problem))}"
        for difference in verification.differences
    ]
    if verification.not_importable:
        reason = yellow("Not compared, because the original can't be imported here:")
        lines.append(f"{reason} {', '.join(verification.not_importable)}")
    compared, different = len(verification.compared), len(verification.differences)
    outcome = red(f"{different} changed") if different else green("no differences")
    modules = f"{compared} module{'' if compared == 1 else 's'}"
    lines.append(f"Compared {modules}: {outcome}.")
    if verification.command_problem is not None:
        problem = red(printable(verification.command_problem))
        lines.append(f"The command fails with the slimmed wheel: {problem}")
    elif verification.command is not None:
        lines.append(f"The command {green('succeeds')} with both wheels.")
    return "\n".join(lines)


def diagnosis_as_text(diagnosis: Diagnosis, *, show_all: bool) -> str:
    """Return what `slimify diagnose` prints."""
    report = diagnosis.report
    lines = [
        f"{bold(printable(report.wheel.name))} ({format_size(report.size)})",
        "",
        f"Tried to remove {_count_items(diagnosis.tried)}.",
    ]
    # Everything that breaks at the same place can be solved there at once.
    groups: dict[object, list[Need]] = {}
    for need in diagnosis.needs:
        problem, item = need.problem, need.item
        kind = item.line if item.line in {None, CODE, COMMENTS} else "docstring"
        place = (problem.path, problem.line) if problem.path else problem.message
        groups.setdefault((kind, place), []).append(need)
    for needs in groups.values():
        lines += ["", *_need_section(needs, show_all=show_all)]

    lines.append("")
    if diagnosis.not_importable:
        lines += [yellow("Not checked, because the original can't be imported here:")]
        lines += [*shorten_list(diagnosis.not_importable, show_all=show_all), ""]
    if not diagnosis.needs:
        lines.append(green("Nothing breaks."))
    size = format_size(report.new_size)
    rest = " without the rest" if diagnosis.needs else ""
    verb = "Would be" if report.output is None else "Now"
    smaller = green(f"{report.savings_percent:.1f}% smaller")
    lines.append(f"{verb} {size}{rest}, {smaller}.")
    if extra := report.new_size - diagnosis.size_without_needs:
        lines.append(f"What is needed takes {format_size(extra)}.")
    if report.output is not None:
        lines.append(f"Written to {printable(str(report.output))}")
    return "\n".join(lines)


def _need_section(needs: Sequence[Need], *, show_all: bool) -> list[str]:
    problem = needs[0].problem
    where = "The command"
    if problem.path is not None:
        where = f"{problem.path}:{problem.line}"
    elif problem.module is not None:
        where = f"import {problem.module}"
    needed = _count_items([n.item for n in needs])
    lines = [f"{bold(printable(where))} needs {needed}:"]
    lines += shorten_list([describe_item(n.item) for n in needs], show_all=show_all)
    if problem.code:
        lines.append(f"Code: {printable(problem.code)}")
    message = printable(problem.message)
    if len(message) > MESSAGE_LENGTH and not show_all:
        message = f"{message[:MESSAGE_LENGTH]}..."
    tip = f"{green('Tip:')} {find_tip(needs[0].item, problem)}"
    return [*lines, f"{yellow('Problem:')} {message}", tip]


def find_tip(item: Item, problem: Problem) -> str:
    """Return how to change a package, so that it no longer needs something."""
    if item.line is None:
        return "leave these files in with the keep setting, or stop using them."
    if item.line == COMMENTS:
        return (
            "it reads its own source, so put '# slimify: keep-comments' in these files."
        )
    if item.line == CODE:
        return (
            "find out which kind of code it needs, and leave that out of the settings. "
            "Or put '# slimify: keep-code' in these files."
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
        (sum((i.line or 0) > 0 for i in items), "docstring"),
    ]
    parts = [f"{n:,} {name}{'' if n == 1 else 's'}" for n, name in counts if n]
    for kind, name in ((COMMENTS, "the comments"), (CODE, "some code")):
        if count := sum(i.line == kind for i in items):
            parts.append(f"{name} of {count_files(range(count))}")
    *most, last = parts or ["nothing"]
    return f"{', '.join(most)} and {last}" if most else last


def describe_item(item: Item) -> str:
    """Return where to find something that could be removed."""
    if item.line is None:
        return item.path
    if item.line == COMMENTS:
        return f"{item.path} (comments)"
    if item.line == CODE:
        return f"{item.path} (code)"
    return f"{item.path}:{item.line} {item.name}"


def makeup_section(makeup: Makeup, *, show_all: bool) -> list[str]:
    """Return the lines that show what a wheel is made of."""
    lines = [bold("Made of:")]
    longest = max(len(_title(part.kind)) for part in makeup.parts)
    # The bars get the space that the numbers in front and the titles leave
    width = min(BAR_WIDTH, ROOM_FOR_BARS - longest)
    for part in makeup.parts:
        share = part.size / makeup.size
        unnecessary = isinstance(part.kind, Category)
        title = _title(part.kind)
        lines.append(
            f"  {_size_column(part.size)}  {f'{share:.1%}':>6}  "
            f"{bar(part.size / makeup.parts[0].size, width, warn=unnecessary)}"
            f"{yellow(title) if unnecessary else title}"
        )
    lines += ["", bold("Largest files:")]
    lines += [
        f"  {_size_column(file.size)}  {printable(file.path)}"
        for file in makeup.largest
    ]
    if show_all or _worth_advice(makeup.symbols, makeup):
        rows = [(file.size, file.path) for file in makeup.symbols]
        tip = f"users don't need these, see {SYMBOLS_ADVICE}"
        lines += _advice("Symbols for debuggers", rows, tip, makeup, show_all=show_all)
    if show_all or _worth_advice(makeup.copies, makeup):
        rows = [(copies.size, " = ".join(copies.paths)) for copies in makeup.copies]
        tip = f"one of each may be enough, see {COPIES_ADVICE}"
        lines += _advice("Copies of a file", rows, tip, makeup, show_all=show_all)
    if narrower := [
        n for n in makeup.narrower if show_all or _worth_narrowing(n, makeup)
    ]:
        lines += ["", bold("It could be smaller if it were only for:")]
        lines += [
            f"  {_size_column(n.savings)}  {n.target} ({n.savings / makeup.size:.1%})"
            for n in narrower
        ]
        tip = "slimify takes the other code out of such a wheel, see"
        lines += [f"{green('Tip:')} {tip} {NARROWER_ADVICE}"]
    return lines


def _worth_narrowing(wheel: NarrowerWheel, makeup: Makeup) -> bool:
    return wheel.savings >= WORTH_ADVICE * makeup.size


def _worth_advice(found: Iterable[FileWithSymbols | Copies], makeup: Makeup) -> bool:
    return sum(part.size for part in found) >= WORTH_ADVICE * makeup.size


def _advice(
    title: str,
    found: Sequence[tuple[int, str]],
    tip: str,
    makeup: Makeup,
    *,
    show_all: bool,
) -> list[str]:
    if not found:
        return []
    size = sum(part for part, _ in found)
    rows = [f"  {_size_column(part)}  {printable(text)}" for part, text in found]
    return [
        "",
        f"{bold(f'{title}:')} {format_size(size)} ({size / makeup.size:.1%})",
        *_limited(rows, show_all=show_all),
        f"{green('Tip:')} {tip}",
    ]


def dependencies_section(
    dependencies: Dependencies, size: int, *, show_all: bool
) -> list[str]:
    """Return the lines that show what gets installed along with a wheel."""
    if not dependencies.packages:
        return [f"No dependencies, for {dependencies.environment}."]
    lines = [f"With {_dependencies_summary(dependencies, size)}."]
    if skipped := len(dependencies.packages) - len(dependencies.counted):
        counted = format_size(size + dependencies.counted_size)
        lines.append(f"Without the {skipped} that you don't count, it is {counted}.")
    lines.append("")
    lines += [bold("  Brings in  Saves if dropped")]
    rows = [
        f"  {_size_column(d.total)}  {cyan(f'{format_size(d.freed):>16}')}  "
        f"{_name_package(d.package)}"
        for d in dependencies.direct
    ]
    lines += _limited(rows, show_all=show_all)
    lines += ["", bold("Largest packages:")]
    rows = [
        f"  {_size_column(package.size)}  {_name_package(package)}, "
        f"needed by {printable(', '.join(package.needed_by))}"
        f"{'' if package in dependencies.counted else ' (not counted)'}"
        for package in dependencies.packages
    ]
    return [*lines, *_limited(rows, show_all=show_all)]


def _dependencies_summary(dependencies: Dependencies, size: int) -> str:
    count = len(dependencies.packages)
    return (
        f"{count} {'dependency' if count == 1 else 'dependencies'}, it is "
        f"{format_size(size + dependencies.size)} to download "
        f"for {dependencies.environment}"
    )


def _name_package(package: Package) -> str:
    return printable(f"{package.name} {package.version}")


def _limited(rows: Sequence[str], *, show_all: bool) -> list[str]:
    shown = rows if show_all else rows[:SHOWN_PER_CATEGORY]
    hidden = len(rows) - len(shown)
    return [*shown, *([dim(f"  and {hidden} more (use --all)")] if hidden else [])]


def _section(title: str, files: Sequence[FlaggedFile], *, show_all: bool) -> list[str]:
    shown = files if show_all else files[:SHOWN_PER_CATEGORY]
    total = format_size(sum(file.savings for file in files))
    lines = [f"{bold(yellow(f'{title}:'))} {count_files(files)}, {total}"]
    lines += [f"  {_size_column(f.savings)}  {printable(f.path)}" for f in shown]
    if hidden := files[len(shown) :]:
        size = format_size(sum(file.savings for file in hidden))
        lines.append(
            dim(f"  {size:>9}  in {len(hidden)} more (use --all to list them)")
        )
    return lines


def _size_column(size: int) -> str:
    return cyan(f"{format_size(size):>9}")


def _growth_column(growth: int) -> str:
    text = f"{'+' if growth > 0 else '-'}{format_size(abs(growth))}"
    return yellow(f"{text:>9}") if growth > 0 else green(f"{text:>9}")


def _highlight_savings(size: int, percent: float) -> str:
    return green(f"{format_size(size)} ({percent:.1f}%)")


def _title(kind: Kind | Category) -> str:
    if isinstance(kind, Category):
        return f"{TITLES[kind]} (unnecessary)"
    return KIND_TITLES[kind]


def shorten_list(entries: Sequence[str], *, show_all: bool) -> list[str]:
    """Return the first lines of a list, and how many more there are."""
    shown = entries if show_all else entries[:SHOWN_PER_CATEGORY]
    lines = [f"  {printable(entry)}" for entry in shown]
    if hidden := len(entries) - len(shown):
        lines.append(dim(f"  and {hidden} more (use --all to list them)"))
    return lines


def _markdown_code(text: str) -> str:
    """Show a name from a wheel as it is, so that it can't add its own Markdown."""
    text = printable(text).replace("`", "'").replace("|", "\\|")
    return f"`{text}`"


def count_files(files: Sized) -> str:
    """Return how many files there are, in words."""
    return f"{len(files)} file{'' if len(files) == 1 else 's'}"
