"""Works out on which Python versions and systems a wheel can be installed."""

import ast
import operator
import re
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping
from collections.abc import Set as AbstractSet
from dataclasses import dataclass, replace
from email.parser import HeaderParser
from typing import Any

# No Python 3 will get a higher minor version than this any time soon. A number that is
# too low would make code for a later version look as if nobody can run it.
LAST_MINOR = 99
# Python 2 only has to be told apart from 3, and nobody runs an older one.
PYTHON_2 = (2, 7)
EVERY_VERSION = frozenset({PYTHON_2, *((3, minor) for minor in range(LAST_MINOR + 1))})

Version = tuple[int, int]


@dataclass(frozen=True)
class System:
    """What Python calls a system, in each of the places where code can look."""

    sys_platform: str
    os_name: str
    platform_system: str


WINDOWS = System("win32", "nt", "Windows")
MACOS = System("darwin", "posix", "Darwin")
LINUX = System("linux", "posix", "Linux")
# How the last part of a wheel's name starts. A system that is absent here, such as
# Android, makes the target unknown, and then all code for other systems stays.
SYSTEMS = {
    "win32": WINDOWS,
    "win_": WINDOWS,
    "macosx_": MACOS,
    "linux_": LINUX,
    "manylinux": LINUX,
    "musllinux_": LINUX,
}


@dataclass(frozen=True)
class Target:
    """Where a wheel can be installed. By default that is everywhere."""

    versions: AbstractSet[Version] = EVERY_VERSION
    systems: AbstractSet[System] = frozenset()
    """Empty if this is not known, or if it is every system."""
    names_version: bool = False
    """Whether the name of the wheel has a minor version, and not only `py3`."""
    any_system: bool = False
    """Whether the name of the wheel says that it is for every system."""


ANYWHERE = Target()

Comparison = Callable[[Any, Any], bool]
ORDERS: Mapping[type[ast.cmpop], Comparison] = {
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
}
MATCHES: Mapping[type[ast.cmpop], Comparison] = {
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
    ast.In: lambda value, others: value in others,
    ast.NotIn: lambda value, others: value not in others,
}


def find_target(filename: str, metadata: str) -> Target:
    """Read the target from the name of a wheel, and from its METADATA.

    >>> target = find_target("demo-1.0-cp313-cp313-win_amd64.whl", "")
    >>> sorted(target.versions), [system.os_name for system in target.systems]
    ([(3, 13)], ['nt'])
    """
    parts = filename.removesuffix(".whl").split("-")
    # Without a name and version in front, these are not the tags of a wheel.
    pythons, abis, platforms = parts[-3:] if len(parts) in {5, 6} else ("", "", "")
    versions = frozenset(
        version
        for python in pythons.split(".")
        for abi in abis.split(".")
        for version in _versions_of_tag(python, abi)
    )
    requires = HeaderParser().parsestr(metadata, headersonly=True)["Requires-Python"]
    lowest = _lowest_version(requires or "")
    systems = [_system_of_tag(tag) for tag in platforms.split(".")]
    return Target(
        frozenset(version for version in versions if version >= lowest),
        frozenset(system for system in systems if system)
        if None not in systems
        else frozenset(),
        # A name that isn't understood allows every version, so it names none.
        names_version=(3, 0) not in versions,
        any_system="any" in platforms.split("."),
    )


def narrow(target: Target, version: Version) -> Iterator[tuple[str, Target]]:
    """Yield what wheels for one version or system could be for, if this one has more.

    Of the versions, that is only the given one, or else the lowest. Nobody knows here
    which ones exist, and one that is too high would promise too much.

    >>> target = find_target("demo-1.0-py3-none-any.whl", "")
    >>> [name for name, _ in narrow(target, (3, 13))]
    ['Python 3.13', 'Windows', 'macOS', 'Linux']
    """
    if len(target.versions) > 1:
        chosen = version if version in target.versions else min(target.versions)
        name = f"Python {chosen[0]}.{chosen[1]}"
        yield name, replace(target, versions=frozenset({chosen}), names_version=True)
    if target.any_system or len(target.systems) > 1:
        for name, system in (("Windows", WINDOWS), ("macOS", MACOS), ("Linux", LINUX)):
            if target.any_system or system in target.systems:
                yield name, replace(target, systems=frozenset({system}))


def _versions_of_tag(python: str, abi: str) -> Iterable[Version]:
    found = re.fullmatch(r"(py|cp|pp)([23])(\d*)", python)
    if found is None:
        return EVERY_VERSION
    kind, major, minor = found[1], int(found[2]), int(found[3] or 0)
    # `py311` and the stable ABI mean this version and later, `cp311` only this one.
    if found[3] and kind != "py" and not abi.startswith("abi3"):
        return [(major, minor)]
    return [v for v in EVERY_VERSION if v[0] == major and v[1] >= minor]


def _lowest_version(requires: str) -> Version:
    """Return the lowest version that `Requires-Python` allows.

    Upper limits don't count, because uv ignores them.
    """
    lowest = [(0, 0)]
    for clause in requires.split(","):
        pattern = r"\s*(?:>=|>|~=|==)\s*(\d+)(?:\.(\d+))?(?:\.[\d*]+)*\s*"
        if found := re.fullmatch(pattern, clause):
            lowest.append((int(found[1]), int(found[2] or 0)))
    return max(lowest)


def _system_of_tag(tag: str) -> System | None:
    return next((s for start, s in SYSTEMS.items() if tag.startswith(start)), None)


# Every condition that `Conditions` knows about versions and systems has one of these.
MENTION = re.compile(rb"version_info|platform|\bos\b")


class Conditions:
    """Tells which conditions in a module are the same wherever the wheel runs."""

    def __init__(
        self,
        tree: ast.Module,
        target: Target,
        *,
        versions: bool,
        systems: bool,
        type_checking: bool,
    ) -> None:
        self.names = _find_names(tree)
        self.known: dict[str, Collection[object]] = {}
        if versions:
            # The first and last release of each version. Python orders every other one
            # between these, so a comparison that holds for both always holds.
            self.known["sys.version_info"] = [
                (*version, *rest)
                for version in target.versions
                for rest in ((0, "alpha", 0), (LAST_MINOR, "final", 0))
            ]
        if systems:
            self.known["sys.platform"] = [s.sys_platform for s in target.systems]
            self.known["os.name"] = [s.os_name for s in target.systems]
            self.known["platform.system()"] = [
                s.platform_system for s in target.systems
            ]
        if type_checking:
            self.known["typing.TYPE_CHECKING"] = [False]

    def evaluate(self, test: ast.expr) -> bool | None:
        """Return what the condition always is, or None if that is not known."""
        match test:
            case ast.UnaryOp(op=ast.Not(), operand=operand):
                value = self.evaluate(operand)
                return None if value is None else not value
            case ast.BoolOp(op=op, values=values):
                decisive = isinstance(op, ast.Or)
                for part in values:
                    # In this order, because a part that is not known may do something.
                    value = self.evaluate(part)
                    if value is None or value is decisive:
                        return value
                return not decisive
            case ast.Compare(left=left, ops=[op], comparators=[right]):
                return self._compare(left, op, right)
            case ast.Call(
                func=ast.Attribute(value=left, attr="startswith"),
                args=[ast.Constant(value=str(start))],
                keywords=[],
            ):
                return _all_the_same(
                    value.startswith(start)
                    for value in self._values(left)
                    if isinstance(value, str)
                )
            case _:
                return _all_the_same(
                    value for value in self._values(test) if isinstance(value, bool)
                )

    def _compare(self, left: ast.expr, op: ast.cmpop, right: ast.expr) -> bool | None:
        values = self._values(left)
        # Only the first and last release of a version are in here, so whether it is
        # one of those in between is not known.
        exact = isinstance(left, ast.Subscript) or not any(
            isinstance(value, tuple) for value in values
        )
        compare = {**ORDERS, **(MATCHES if exact else {})}.get(type(op))
        if compare is None:
            return None
        try:
            other = ast.literal_eval(right)
            return _all_the_same(compare(value, other) for value in values)
        except (ValueError, TypeError):
            return None

    def _values(self, node: ast.expr) -> Collection[object]:
        """Return each value that this can have, or nothing if that is not known."""
        if name := self._dotted_name(node):
            return self.known.get(name, ())
        match node:
            case ast.Call(func=function, args=[], keywords=[]):
                name = self._dotted_name(function)
                return self.known.get(f"{name}()", ())
            # The major and minor version only, since a wheel is never for one patch.
            case ast.Subscript(value=value, slice=ast.Constant(value=int(index))) if (
                index in {0, 1}
            ):
                return self._parts(value, index)
            case ast.Attribute(value=value, attr="major" | "minor" as attribute):
                return self._parts(value, ("major", "minor").index(attribute))
            case ast.Subscript(
                value=value,
                slice=ast.Slice(
                    lower=None, upper=ast.Constant(value=int(end)), step=None
                ),
            ) if end in {1, 2}:
                return [v[:end] for v in self._values(value) if isinstance(v, tuple)]
            case _:
                return ()

    def _parts(self, node: ast.expr, index: int) -> Collection[object]:
        return [v[index] for v in self._values(node) if isinstance(v, tuple)]

    def _dotted_name(self, node: ast.expr) -> str | None:
        """Return the full name of what is imported, such as `sys.platform`."""
        if isinstance(node, ast.Name):
            return self.names.get(node.id)
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            module = self.names.get(node.value.id)
            return f"{module}.{node.attr}" if module else None
        return None


def _all_the_same(answers: Iterable[bool]) -> bool | None:
    found = set(answers)
    return found.pop() if len(found) == 1 else None


def _find_names(tree: ast.Module) -> Mapping[str, str]:
    """Return what each imported name stands for, if it can't be anything else."""
    names: dict[str, set[str]] = {}
    for name, meaning in _find_bindings(tree):
        names.setdefault(name, set()).add(meaning)
    return {name: min(found) for name, found in names.items() if len(found) == 1}


def _find_bindings(tree: ast.Module) -> Iterator[tuple[str, str]]:
    for node in ast.walk(tree):
        match node:
            case ast.Import(names=aliases):
                for alias in aliases:
                    top = alias.name.partition(".")[0]
                    yield alias.asname or top, alias.name if alias.asname else top
            case ast.ImportFrom(module=module, names=aliases, level=level):
                # The same constant, and the only one that people import from there.
                source = "typing" if module == "typing_extensions" else module
                for alias in aliases:
                    yield (
                        alias.asname or alias.name,
                        f"{'.' * level}{source}.{alias.name}",
                    )
            case ast.Assign(
                targets=[ast.Name(id="TYPE_CHECKING")], value=ast.Constant(value=False)
            ):
                # Saves importing `typing`, and type checkers know the name.
                yield "TYPE_CHECKING", "typing.TYPE_CHECKING"
            case ast.Name(id=name, ctx=ast.Store() | ast.Del()) | ast.arg(arg=name):
                if name != "TYPE_CHECKING":
                    yield name, ""
            case (
                ast.FunctionDef(name=name)
                | ast.AsyncFunctionDef(name=name)
                | ast.ClassDef(name=name)
                | ast.ExceptHandler(name=str(name))
                | ast.MatchAs(name=str(name))
                | ast.MatchStar(name=str(name))
                | ast.MatchMapping(rest=str(name))
            ):
                yield name, ""
            case _:
                pass
