"""Rules that have to hold for any input, checked with Hypothesis.

A test here describes what is always true, and Hypothesis looks for an example that
breaks it. When it finds one, fix the code and add the example with `@example`.
"""

import contextlib
import csv
import json
import tomllib
from collections.abc import Collection, Iterable, Mapping, Sequence
from pathlib import Path
from typing import cast

import pytest
from hypothesis import HealthCheck, assume, example, given, reject, settings
from hypothesis import strategies as st
from pip._vendor.packaging.markers import Marker

from slimify import dependencies
from slimify._source import CannotSlimError, slim_source, split_source
from slimify._trim import trim_docstring, trim_text
from slimify.badge import badge_json
from slimify.cli import _printable
from slimify.dependencies import _applies, measure_dependencies
from slimify.diagnosis import Problem, _Checks, _search, _Trial
from slimify.inspection import InvalidWheelError, inspect_wheel
from slimify.makeup import measure_wheel
from slimify.settings import (
    Docstrings,
    Settings,
    format_size,
    load_settings,
    parse_size,
)
from slimify.slimming import Item, slim_wheel
from tests.demo import build_package, build_wheel, digest, read_wheel

EVERYTHING = Settings(comments=("all",), docstrings=("all",))

# The directory of a test stays the same for all examples, and each one overwrites
# the files of the one before.
same_directory = settings(suppress_health_check=[HealthCheck.function_scoped_fixture])


# --- Docstrings ---------------------------------------------------------------------

DOC_LINES = st.sampled_from(
    [
        "",
        "Text.",
        "Args:",
        "Returns:",
        "Returns",
        "-------",
        "Parameters",
        "Notes",
        "Example:",
        "Examples",
        ">>> f(1)",
        "... x",
        "1",
        "```python",
        "```",
        ":param a: One.",
        "a: One.",
        "Back\\slash",
        'It\'s "quoted"',
        "é",
    ]
)
DOCS = st.lists(st.tuples(st.sampled_from(["", "    ", "        "]), DOC_LINES)).map(
    lambda lines: "\n".join(indent + line for indent, line in lines)
)
PARTS = st.sets(st.sampled_from(Docstrings).filter(lambda part: part != Docstrings.ALL))


def is_part_of(few: Iterable[str], many: Iterable[str]) -> bool:
    """Tell whether all of these are among the others, in the same order."""
    remaining = iter(many)
    return all(item in remaining for item in few)


@given(DOCS, PARTS)
def test_trimming_only_leaves_lines_out(text: str, parts: set[str]) -> None:
    """No line is changed or moved, and the summary always stays."""
    before = text.rstrip().split("\n")
    after = trim_text(text, parts).rstrip().split("\n")
    assert is_part_of([line.rstrip() for line in after], [x.rstrip() for x in before])
    assert after[0].rstrip() == before[0].rstrip()


@pytest.mark.filterwarnings("ignore:.*invalid escape sequence")
@given(DOCS, PARTS, st.sampled_from(['"""', "'''", 'r"""']))
def test_trimmed_literal_means_the_trimmed_text(
    text: str, parts: set[str], quotes: str
) -> None:
    """The source of a docstring is cut, and what it stands for is cut the same way."""
    literal = f"{quotes}{text}{quotes[-3:]}"
    try:
        value = eval(literal)
    except SyntaxError:
        reject()
    result = trim_docstring(literal, parts)
    assert eval(result) in {value, trim_text(value, parts)}


# --- Source code --------------------------------------------------------------------


@given(st.text(max_size=60) | st.binary(max_size=60).map(lambda b: b.decode("latin-1")))
@example("x = 1\x0c# a\n")
@example("\ufeff# a")
def test_any_text_is_slimmed_or_refused(text: str) -> None:
    """Something that is not Python never gives another error."""
    source = text.encode(errors="surrogatepass")
    split_source(source)
    try:
        result = slim_source(source, EVERYTHING)
    except CannotSlimError:
        return
    assert len(result) <= len(source) + len(b"pass")
    assert result.count(b"\n") == source.count(b"\n")


# --- Wheels -------------------------------------------------------------------------

NAMES = st.lists(
    st.sampled_from(
        [
            "demo",
            "tests",
            "docs",
            "include",
            "__pycache__",
            "x.data",
            "x.dist-info",
            "purelib",
            "data",
            "__init__.py",
            "test_a.py",
            "a.py",
            "a.pyc",
            "a.c",
            "README.md",
            "setup.py",
            'with, "quotes"',
            "é",
            ".",
            "..",
            "",
        ]
    ),
    min_size=1,
    max_size=4,
).map("/".join)
# A name that ends in a slash is a directory, which is not a part of the new wheel.
FILE_NAMES = NAMES.filter(lambda name: name and not name.endswith("/"))
CONTENTS = st.sampled_from(
    [
        "",
        "import demo.tests.test_a\n",
        "from . import a  # note\n",
        "from ...... import a\n",
        '"""Doc."""\nx = "README.md"\n',
        "def test_a(): ...\n",
        "print 'hello'",
        "\x00",
    ]
)
FILES = st.dictionaries(FILE_NAMES, CONTENTS, max_size=6)
SETTINGS = st.builds(
    Settings,
    comments=st.sampled_from([(), ("all",)]),
    docstrings=st.sampled_from([(), ("all",)]),
    keep=st.sampled_from([(), ("demo/tests",), ("*.py",)]),
    remove=st.sampled_from([(), ("*.md",), ("*",)]),
)


def is_readable(wheel: Path) -> bool:
    """Tell whether a wheel is refused with a clear error, or not."""
    try:
        inspect_wheel(wheel)
    except InvalidWheelError:
        return False
    return True


@same_directory
@given(FILES, SETTINGS)
def test_any_wheel_stays_complete(
    tmp_path: Path, files: dict[str, str], chosen: Settings
) -> None:
    """Whatever is in it, only what the report says is gone, and RECORD is right."""
    wheel = build_wheel(tmp_path, files)
    assume(is_readable(wheel))
    before = read_wheel(wheel)
    report = slim_wheel(wheel, tmp_path / "out", chosen)
    assert report.output is not None
    after = read_wheel(report.output)

    assert report.new_size == report.output.stat().st_size <= report.size
    removed = {file.path for file in report.removed}
    assert after.keys() == before.keys() - removed
    changed = {file.path for file in report.changed}
    path = "greetings-1.0.dist-info/RECORD"
    assert {n for n in after if after[n] != before[n]} - {path} == changed
    rows = csv.reader(after[path].decode().splitlines())
    record = {name: (hashed, size) for name, hashed, size in rows}
    assert record.pop(path) == ("", "")
    assert record == {
        name: (f"sha256={digest(data)}", str(len(data)))
        for name, data in after.items()
        if name != path
    }
    # Everything that can go is gone, so there is nothing left to do.
    assert slim_wheel(report.output, None, chosen).changed == ()


@same_directory
@given(FILES, SETTINGS)
def test_parts_always_add_up(
    tmp_path: Path, files: dict[str, str], chosen: Settings
) -> None:
    """Every byte of a wheel is counted once."""
    wheel = build_wheel(tmp_path, files)
    assume(is_readable(wheel))
    makeup = measure_wheel(wheel, chosen)
    assert sum(part.size for part in makeup.parts) == wheel.stat().st_size
    installed = sum(len(data) for data in read_wheel(wheel).values())
    assert sum(part.installed_size for part in makeup.parts) == installed
    report = inspect_wheel(wheel, chosen)
    assert not {file.path for file in report.flagged} & set(report.in_use)


@same_directory
@given(st.data())
def test_damaged_wheel_is_refused_or_read(tmp_path: Path, data: st.DataObject) -> None:
    """A damaged file gives the error that is documented, and never another one."""
    wheel = build_wheel(tmp_path)
    content = bytearray(wheel.read_bytes())
    # The list of files is at the end, and most of what can go wrong is there.
    positions = st.integers(-1500, -1) | st.integers(0, len(content) - 1)
    for position in data.draw(st.lists(positions, min_size=1, max_size=4)):
        content[position] = data.draw(st.integers(0, 255))
    wheel.write_bytes(content)
    for action in (inspect_wheel, measure_wheel, slim_wheel):
        with contextlib.suppress(InvalidWheelError):
            action(wheel)


# --- Settings and numbers -----------------------------------------------------------

PATTERNS = st.text(
    st.characters(codec="utf-8", exclude_categories=["C", "Z"], exclude_characters=","),
    min_size=1,
)
OPTIONS = st.fixed_dictionaries(
    {},
    optional={
        "comments": st.lists(st.sampled_from(["all", "todos", "# region*"])),
        "docstrings": st.lists(st.sampled_from(["all", "private:sections"])),
        "keep": st.lists(PATTERNS, min_size=1),
        "remove": st.lists(PATTERNS, min_size=1),
        "max-size": st.integers(0, 10**12),
        "exclude-dependencies": st.lists(PATTERNS.filter(lambda n: n != "none")),
    },
)


@same_directory
@given(OPTIONS)
def test_settings_mean_the_same_everywhere(
    tmp_path: Path, options: dict[str, list[str] | int]
) -> None:
    """A file, the environment and options are three ways to write one thing."""
    text = "\n".join(
        f"{key} = {json.dumps(value, ensure_ascii=False)}"
        for key, value in options.items()
    )
    assert tomllib.loads(text) == options
    (tmp_path / "slimify.toml").write_text(text, encoding="utf-8")
    from_file = load_settings(directory=tmp_path, environ={})
    environ = {
        f"SLIMIFY_{key.upper().replace('-', '_')}": (
            str(value) if isinstance(value, int) else ",".join(value)
        )
        for key, value in options.items()
    }
    nowhere = tmp_path / "nowhere"
    assert load_settings(directory=nowhere, environ=environ) == from_file
    assert load_settings(options, directory=nowhere, environ={}) == from_file


@given(st.integers(0, 10**11))
def test_sizes_can_be_read_back(size: int) -> None:
    """What slimify prints can be used as a limit, and is close to the real size."""
    text = format_size(size)
    assert parse_size(text) == pytest.approx(size, rel=0.051)
    assert len(text) <= len("999.9 MB")


@given(st.integers(1, 10**9), st.integers(0, 10**9))
def test_badge_never_promises_too_much(size: int, new_size: int) -> None:
    """The percentage on it is at most what was saved, and less than one percent off."""
    message = json.loads(badge_json(size, new_size))["message"]
    shown_size, savings = message.removesuffix(")").split(" (")
    assert shown_size == format_size(new_size)
    if savings == "nothing to remove":
        assert new_size >= size
        return
    percent = 0 if savings.startswith("<1%") else int(savings.split("%")[0])
    assert percent <= 100 * (size - new_size) / size < percent + 1


@given(st.text())
def test_printed_text_is_harmless(text: str) -> None:
    """A name from a wheel can't send commands to a terminal, or start a new line."""
    printed = _printable(text)
    assert printed.isascii()
    assert printed.isprintable()


# --- Dependencies -------------------------------------------------------------------

VERSIONS = st.sampled_from(["3", "3.9", "3.10", "3.11", "3.11.0", "3.13", "4.0"])
COMPARISONS = st.sampled_from(["<", "<=", "==", "!=", ">=", ">"])
VERSION_MARKERS = st.builds(
    "{} {} '{}'".format,
    st.sampled_from(["python_version", "python_full_version"]),
    COMPARISONS,
    VERSIONS,
) | st.builds("'{}' {} python_version".format, VERSIONS, COMPARISONS)
WORDS = st.sampled_from(["linux", "win32", "", "dev", "Dev_Tools"])
WORD_MARKERS = st.builds(
    "{} {} '{}'".format,
    st.sampled_from(["sys_platform", "extra"]),
    st.sampled_from(["==", "!="]),
    WORDS,
)
MARKERS = st.recursive(
    VERSION_MARKERS | WORD_MARKERS,
    lambda inner: st.one_of(
        st.builds("({}) and {}".format, inner, inner),
        st.builds("{} or ({})".format, inner, inner),
    ),
    max_leaves=5,
)


@given(
    MARKERS,
    st.sampled_from(["3.9.1", "3.11.0", "3.13.2", "4.0.0"]),
    st.sampled_from(["linux", "win32"]),
    st.sampled_from(["", "dev", "dev-tools"]),
)
def test_any_condition_means_the_same_as_for_pip(
    marker: str, version: str, platform: str, extra: str
) -> None:
    """Conditions are read without a library, so compare with the real one."""
    values = {
        "python_version": version.rpartition(".")[0],
        "python_full_version": version,
        "sys_platform": platform,
        "extra": extra,
    }
    assert _applies(marker, values) == Marker(marker).evaluate(values)


LETTERS = "abcdef"
GRAPHS = st.fixed_dictionaries(
    {name: st.sets(st.sampled_from(["app", *LETTERS])) for name in ["app", *LETTERS]}
)


def closure(graph: Mapping[str, Collection[str]], start: Iterable[str]) -> set[str]:
    """Return everything that these need, in the simplest way that works."""
    found = set(start)
    while more := {other for name in found for other in graph[name]} - found:
        found |= more
    return found


@same_directory
@given(GRAPHS, st.sets(st.sampled_from(LETTERS)))
def test_any_dependencies_are_measured(
    tmp_path: Path, graph: dict[str, set[str]], excluded: set[str]
) -> None:
    """Totals and savings are right for any graph, also with circles in it."""
    present = closure(graph, ["app"])
    sizes = {name: 2**n for n, name in enumerate(LETTERS)}
    report = {
        "environment": {
            "python_version": "3.13",
            "platform_system": "Linux",
            "platform_machine": "x86_64",
        },
        "install": [
            {
                "metadata": {
                    "name": name,
                    "version": "1",
                    "requires_dist": sorted(graph[name]),
                },
                "download_info": {"url": name},
            }
            for name in sorted(present)
        ],
    }
    wheel = build_package(tmp_path, "app", 1)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(dependencies, "_ask_pip", lambda *_: report)
        patch.setattr(dependencies, "_download_size", sizes.__getitem__)
        result = measure_dependencies(wheel, exclude=tuple(excluded))

    others = present - {"app"}
    assert {package.name for package in result.packages} == others
    assert result.size == sum(sizes[name] for name in others)
    for package in result.packages:
        needed_by = {n for n in present if package.name in graph[n]} - {package.name}
        assert set(package.needed_by) == needed_by

    assert {d.package.name for d in result.direct} == graph["app"] - {"app"}
    alone = {**graph, "app": set()}
    for direct in result.direct:
        name = direct.package.name
        without = {**graph, "app": graph["app"] - {name}}
        freed = others - closure(without, ["app"])
        assert direct.freed == sum(sizes[n] for n in freed)
        assert direct.freed_packages == len(freed)
        assert direct.total == sum(sizes[n] for n in closure(alone, [name]) - {"app"})

    left = {name: needs - excluded for name, needs in graph.items()}
    counted = {package.name for package in result.counted}
    assert counted == closure(left, ["app"]) - {"app"}


# --- Diagnosis ----------------------------------------------------------------------


class FakeTrial:
    """A package of which things can be removed, without any files."""

    def __init__(self, count: int) -> None:
        """Make this many things."""
        self.items = tuple(Item(str(n)) for n in range(count))
        self.removed: set[Item] = set()

    def remove(self, items: Collection[Item]) -> None:
        """Remove these, and put back the rest."""
        self.removed = set(items)


class FakeChecks:
    """A package that breaks when all things of a group are gone."""

    def __init__(self, trial: FakeTrial, groups: Mapping[str, list[set[int]]]) -> None:
        """Set the groups that each module needs."""
        self.trial = trial
        self.groups = {
            where: [{trial.items[n] for n in group} for group in found]
            for where, found in groups.items()
        }

    def broken(self, where: str) -> bool:
        """Tell whether something that has to stay is gone."""
        return any(group <= self.trial.removed for group in self.groups[where])

    def import_all(self) -> Problem | None:
        """Import both modules."""
        return self.import_these(["a", "b"])

    def import_these(self, modules: Sequence[str]) -> Problem | None:
        """Import some modules."""
        broken = [module for module in modules if self.broken(module)]
        return Problem("broken", broken[0]) if broken else None

    def run_command(self) -> Problem | None:
        """Run the command."""
        return Problem("failed") if self.broken("command") else None


GROUPS = st.lists(st.sets(st.integers(0, 11), min_size=1, max_size=3), max_size=3)


@given(
    st.integers(12, 20),
    st.fixed_dictionaries({"a": GROUPS, "b": GROUPS, "command": GROUPS}),
)
def test_search_finds_enough_and_not_too_much(
    count: int, groups: dict[str, list[set[int]]]
) -> None:
    """The package works without the rest, and breaks without any one that stays.

    When groups overlap, one that is found later can make an earlier one superfluous.
    Looking for that would take another run for each, so there it is allowed.
    """
    trial = FakeTrial(count)
    checks = FakeChecks(trial, groups)
    found = list(_search(cast("_Trial", trial), cast("_Checks", checks)))
    needed = [need.item for need in found]
    assert len(needed) == len(set(needed))

    def breaks(removed: set[Item]) -> bool:
        trial.remove(removed)
        return any(map(checks.broken, groups))

    rest = set(trial.items) - set(needed)
    assert not breaks(rest)
    members = [n for found in groups.values() for group in found for n in group]
    if len(members) == len(set(members)):
        assert len(needed) == sum(map(len, groups.values()))
        for item in needed:
            assert breaks(rest | {item}), item
