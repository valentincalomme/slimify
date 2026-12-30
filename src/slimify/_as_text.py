"""Turns reports into the text and Markdown that people read."""

from collections.abc import Collection, Sequence, Sized

from slimify.dependencies import Dependencies, Package
from slimify.diagnosis import Diagnosis, Need, Problem
from slimify.inspection import Category, FlaggedFile, Report
from slimify.makeup import Kind, Makeup
from slimify.settings import format_size
from slimify.slimming import COMMENTS, Item, SlimReport
from slimify.verification import Verification

SHOWN_PER_CATEGORY = 10
MESSAGE_LENGTH = 200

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
    lines = [f"{printable(report.wheel.name)} ({size}, {installed} installed)", ""]
    lines += [*makeup_section(makeup), ""]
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
            f"{format_size(report.savings)} ({report.savings_percent:.1f}%) smaller."
        )
    else:
        lines.append("No unnecessary files found.")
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
    return "\n".join(lines)


def slimming_as_text(
    report: SlimReport, verification: Verification | None, *, show_all: bool
) -> str:
    """Return what `slimify slim` prints about one wheel."""
    size, new_size = format_size(report.size), format_size(report.new_size)
    lines = [f"{printable(report.wheel.name)} ({size})", ""]
    if report.removed:
        lines += [f"Removed {count_files(report.removed)}:"]
        lines += shorten_list([file.path for file in report.removed], show_all=show_all)
        lines += [""]
    if report.changed:
        saved = sum(file.size - file.new_size for file in report.changed)
        lines += [
            (
                f"Shortened {count_files(report.changed)} by {format_size(saved)} "
                "before compression."
            ),
            "",
        ]
    if report.skipped:
        lines += [f"Left {count_files(report.skipped)} unchanged, to be safe:"]
        entries = [f"{file.path}: {file.reason}" for file in report.skipped]
        lines += [*shorten_list(entries, show_all=show_all), ""]
    if report.reads_docstrings:
        lines += ["These files read docstrings, so compare the wheels with verify:"]
        lines += shorten_list(report.reads_docstrings, show_all=show_all)
        lines += [""]

    if not report.removed and not report.changed:
        lines.append("Nothing to remove.")
    else:
        verb = "Would be" if report.output is None else "Now"
        # Another program can have compressed the original better than Python does.
        difference = "smaller" if report.savings >= 0 else "larger"
        percent = f"{abs(report.savings_percent):.1f}%"
        lines.append(f"{verb} {new_size}, {percent} {difference}.")
    if verification is not None:
        lines.append(verification_as_text(verification))
    if verification is not None and not verification.passed:
        lines.append("Nothing was written, because the smaller wheel may be broken.")
    elif report.output is None:
        lines.append("This was a dry run, so nothing was written.")
    else:
        lines.append(f"Written to {printable(str(report.output))}")
    return "\n".join(lines)


def verification_as_text(verification: Verification) -> str:
    """Return what `slimify verify` prints."""
    lines = [
        f"{difference.module}: {printable(difference.problem)}"
        for difference in verification.differences
    ]
    if verification.not_importable:
        names = ", ".join(verification.not_importable)
        lines += [f"Not compared, because the original can't be imported here: {names}"]
    compared, different = len(verification.compared), len(verification.differences)
    result = f"{different} changed" if different else "no differences"
    modules = f"{compared} module{'' if compared == 1 else 's'}"
    lines += [f"Compared {modules}: {result}."]
    return "\n".join(lines)


def diagnosis_as_text(diagnosis: Diagnosis, *, show_all: bool) -> str:
    """Return what `slimify diagnose` prints."""
    report = diagnosis.report
    lines = [
        f"{printable(report.wheel.name)} ({format_size(report.size)})",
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
        lines += [*shorten_list(diagnosis.not_importable, show_all=show_all), ""]
    if not diagnosis.needs:
        lines.append("Nothing breaks.")
    size = format_size(report.new_size)
    rest = " without the rest" if diagnosis.needs else ""
    verb = "Would be" if report.output is None else "Now"
    lines.append(f"{verb} {size}{rest}, {report.savings_percent:.1f}% smaller.")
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
    lines = [f"{printable(where)} needs {_count_items([n.item for n in needs])}:"]
    lines += shorten_list([describe_item(n.item) for n in needs], show_all=show_all)
    if problem.code:
        lines.append(f"Code: {printable(problem.code)}")
    message = printable(problem.message)
    if len(message) > MESSAGE_LENGTH and not show_all:
        message = f"{message[:MESSAGE_LENGTH]}..."
    return [*lines, f"Problem: {message}", f"Tip: {find_tip(needs[0].item, problem)}"]


def find_tip(item: Item, problem: Problem) -> str:
    """Return how to change a package, so that it no longer needs something."""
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
        parts.append(f"the comments of {count_files(range(comments))}")
    *most, last = parts or ["nothing"]
    return f"{', '.join(most)} and {last}" if most else last


def describe_item(item: Item) -> str:
    """Return where to find something that could be removed."""
    if item.line is None:
        return item.path
    if item.line == COMMENTS:
        return f"{item.path} (comments)"
    return f"{item.path}:{item.line} {item.name}"


def makeup_section(makeup: Makeup) -> list[str]:
    """Return the lines that show what a wheel is made of."""
    lines = ["Made of:"]
    for part in makeup.parts:
        share = f"{100 * part.size / makeup.size:.1f}%"
        lines.append(f"  {format_size(part.size):>9}  {share:>6}  {_title(part.kind)}")
    lines += ["", "Largest files:"]
    lines += [
        f"  {format_size(file.size):>9}  {printable(file.path)}"
        for file in makeup.largest
    ]
    return lines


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
    lines += ["  Brings in  Saves if dropped"]
    rows = [
        f"  {format_size(d.total):>9}  {format_size(d.freed):>16}  "
        f"{_name_package(d.package)}"
        for d in dependencies.direct
    ]
    lines += _limited(rows, show_all=show_all)
    lines += ["", "Largest packages:"]
    rows = [
        f"  {format_size(package.size):>9}  {_name_package(package)}, "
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
    return [*shown, *([f"  and {hidden} more (use --all)"] if hidden else [])]


def _section(title: str, files: Sequence[FlaggedFile], *, show_all: bool) -> list[str]:
    shown = files if show_all else files[:SHOWN_PER_CATEGORY]
    total = format_size(sum(file.savings for file in files))
    lines = [f"{title}: {count_files(files)}, {total}"]
    lines += [f"  {format_size(f.savings):>9}  {printable(f.path)}" for f in shown]
    if hidden := files[len(shown) :]:
        size = format_size(sum(file.savings for file in hidden))
        lines.append(f"  {size:>9}  in {len(hidden)} more (use --all to list them)")
    return lines


def _title(kind: Kind | Category) -> str:
    if isinstance(kind, Category):
        return f"{TITLES[kind]} (unnecessary)"
    return KIND_TITLES[kind]


def shorten_list(entries: Sequence[str], *, show_all: bool) -> list[str]:
    """Return the first lines of a list, and how many more there are."""
    shown = entries if show_all else entries[:SHOWN_PER_CATEGORY]
    lines = [f"  {printable(entry)}" for entry in shown]
    if hidden := len(entries) - len(shown):
        lines.append(f"  and {hidden} more (use --all to list them)")
    return lines


def _markdown_code(text: str) -> str:
    """Show a name from a wheel as it is, so that it can't add its own Markdown."""
    text = printable(text).replace("`", "'").replace("|", "\\|")
    return f"`{text}`"


def count_files(files: Sized) -> str:
    """Return how many files there are, in words."""
    return f"{len(files)} file{'' if len(files) == 1 else 's'}"


def printable(text: str) -> str:
    """Escape control characters, and characters that some terminals can't show."""
    return text.encode("unicode_escape").decode("ascii").replace("\\\\", "\\")
