"""Measure what else gets downloaded when a wheel is installed."""

# Why pip does this, and not code of our own:
# https://valentincalomme.github.io/slimify/contributing/decisions/#ask-pip-about-dependencies

import ast
import importlib.util
import json
import logging
import os
import re
import shutil
import sys
import tempfile
import urllib.parse
import urllib.request
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TypeVar

from slimify._log import redact, run
from slimify._progress import step, track
from slimify.inspection import open_wheel
from slimify.settings import Settings

__all__ = [
    "Dependencies",
    "DependencyError",
    "DirectDependency",
    "Package",
    "download_wheel",
    "install_dependencies",
    "measure_dependencies",
]

_LOG = logging.getLogger(__name__)

TIMEOUT = 60
REQUIREMENT = re.compile(
    r"\s*([\w.-]+)\s*(?:\[([^\]]*)\])?([^;]*)(?:;(.*))?", re.DOTALL
)
VERSION_NAMES = frozenset(
    {"python_version", "python_full_version", "implementation_version"}
)


class DependencyError(Exception):
    """The dependencies can't be found, or not how large they are."""


@dataclass(frozen=True)
class Package:
    """A package that gets installed because of the wheel."""

    name: str
    version: str
    size: int
    """Size of the download, in bytes."""
    needed_by: tuple[str, ...]
    """The packages that ask for it."""


@dataclass(frozen=True)
class DirectDependency:
    """A package that the wheel itself asks for."""

    package: Package
    total: int
    """Size of the package and everything that it needs, in bytes."""
    freed: int
    """How much less there is to download without this dependency, in bytes.

    This leaves out what other dependencies need too.
    """
    freed_packages: int


@dataclass(frozen=True)
class Dependencies:
    """Everything that gets installed because of a wheel."""

    packages: tuple[Package, ...]
    """All of them, largest first."""
    direct: tuple[DirectDependency, ...]
    """The ones that the wheel asks for, largest savings first."""
    counted: tuple[Package, ...]
    """The ones that count, after including and excluding some."""
    environment: str
    """What the packages were chosen for, such as `Python 3.13 on Linux x86_64`."""

    @property
    def size(self) -> int:
        """Size of all downloads together, without the wheel itself."""
        return sum(package.size for package in self.packages)

    @property
    def counted_size(self) -> int:
        """Size of the downloads that count."""
        return sum(package.size for package in self.counted)

    def missing(self, names: Iterable[str]) -> list[str]:
        """Return the names that are not among the dependencies."""
        found = {normalize(package.name) for package in self.packages}
        return [name for name in names if normalize(name) not in found]


Node = tuple[str, str]
"""A package and one of its extras, or an empty string for the package itself."""


def measure_dependencies(
    wheel: str | os.PathLike[str],
    extras: Iterable[str] = (),
    include: Iterable[str] = (),
    exclude: Iterable[str] = (),
    *,
    index_url: str | None = None,
) -> Dependencies:
    """Find out what gets installed along with a wheel, and how large that is.

    This asks pip what it would install in an empty environment, for the Python and
    system that slimify runs on. Nothing is installed, and no code of the packages is
    run. It uses the package index at `index_url`, or else the one that pip is set up
    for. Files are only downloaded if the index doesn't tell how large they are.

    With `include`, only those packages count, with everything that they need. What
    is in `exclude` doesn't count, and neither does what only those need.

    Raises `DependencyError` if that fails, `InvalidWheelError` if the file is not a
    wheel, and `OSError` if it can't be opened.
    """
    wheel = Path(wheel).resolve()
    # Gives a clear error for a file that is not a wheel.
    with open_wheel(wheel, Settings()):
        pass
    extras = tuple(extras)
    report = _ask_pip(wheel, extras, index_url)
    environment: dict[str, str] = report["environment"]
    installed = {
        normalize(item["metadata"]["name"]): item for item in report["install"]
    }
    root = normalize(wheel.name.split("-")[0])
    edges = _Edges(
        {
            name: item["metadata"].get("requires_dist", [])
            for name, item in installed.items()
        },
        environment,
    )
    start = [(root, ""), *((root, normalize(extra)) for extra in extras)]

    others = [name for name in installed if name != root]
    sizes = _measure_sizes({name: installed[name] for name in others}, index_url)

    needed_by: dict[str, set[str]] = {name: set() for name in others}
    for node in edges.reach(start):
        for name, _ in edges.of(node):
            if name in needed_by and name != node[0]:
                needed_by[name].add(node[0])
    names = {n: i["metadata"]["name"] for n, i in installed.items()}
    packages = {
        name: Package(
            name=names[name],
            version=installed[name]["metadata"]["version"],
            size=sizes[name],
            needed_by=tuple(sorted(names[other] for other in needed_by[name])),
        )
        for name in others
    }

    def reached(nodes: Iterable[Node], without: str | None = None) -> set[str]:
        """Return the packages that these need, if the wheel didn't ask for one."""

        def skip(node: Node, other: Node) -> bool:
            return node[0] == root and other[0] == without

        return {n for n, _ in edges.reach(nodes, skip)} & packages.keys()

    def brought_in(name: str) -> set[str]:
        """Return what a dependency needs, itself included, but not via the wheel."""
        nodes = [node for node in asked if node[0] == name]
        found = edges.reach(nodes, lambda node, _: node[0] == root)
        return {n for n, _ in found} & packages.keys()

    everything = reached(start)
    asked = [n for s in edges.reach(start) if s[0] == root for n in edges.of(s)]
    direct = []
    for name in sorted(n for n in others if root in needed_by[n]):
        freed = everything - reached(start, without=name)
        direct.append(
            DirectDependency(
                package=packages[name],
                total=sum(sizes[n] for n in brought_in(name)),
                freed=sum(sizes[n] for n in freed),
                freed_packages=len(freed),
            )
        )
    excluded = {normalize(name) for name in exclude}
    included = {normalize(name) for name in include}
    allowed = edges.reach(start, lambda _, other: other[0] in excluded)
    counted = {name for name, _ in allowed}
    if included:
        nodes = [node for node in edges.reach(start) if node[0] in included]
        found = edges.reach(nodes, lambda node, _: node[0] == root)
        counted &= {name for name, _ in found}

    def largest_first(names: Iterable[str]) -> tuple[Package, ...]:
        chosen = [packages[name] for name in names]
        return tuple(sorted(chosen, key=lambda p: (-p.size, p.name)))

    return Dependencies(
        packages=largest_first(packages),
        counted=largest_first(counted & packages.keys()),
        direct=tuple(
            sorted(direct, key=lambda d: (-d.freed, -d.total, d.package.name))
        ),
        environment=(
            f"Python {environment['python_version']} on "
            f"{environment['platform_system']} {environment['platform_machine']}"
        ),
    )


class _Edges:
    """Which packages ask for which others."""

    def __init__(
        self,
        requirements: Mapping[str, Collection[str]],
        environment: Mapping[str, str],
    ) -> None:
        self.requirements = requirements
        self.environment = environment

    def of(self, node: Node) -> Iterator[Node]:
        """Yield what a package asks for, or what one of its extras adds to that."""
        name, extra = node
        if extra:
            yield name, ""
        for text in self.requirements.get(name, ()):
            found = REQUIREMENT.match(text)
            if found is None:
                continue
            other, extras, _, marker = found.groups()
            if marker and not _applies(marker, {**self.environment, "extra": extra}):
                continue
            if normalize(other) in self.requirements:
                yield normalize(other), ""
                for wanted in (extras or "").split(","):
                    if wanted.strip():
                        yield normalize(other), normalize(wanted)

    def reach(
        self,
        start: Iterable[Node],
        skip: Callable[[Node, Node], bool] = lambda _node, _other: False,
    ) -> set[Node]:
        """Return everything that is needed, without following what `skip` refuses."""
        seen: set[Node] = set()
        waiting = list(start)
        while waiting:
            node = waiting.pop()
            if node in seen:
                continue
            seen.add(node)
            waiting += [other for other in self.of(node) if not skip(node, other)]
        return seen


# The `packaging` library can do this too, but slimify has no dependencies:
# https://valentincalomme.github.io/slimify/contributing/decisions/#pure-python-without-dependencies
def _applies(marker: str, values: Mapping[str, str]) -> bool:
    """Tell whether a condition holds, such as `python_version < "3.12"`.

    Conditions look like Python. One that can't be read counts as true, because pip
    has already chosen what to install.

    >>> _applies("os_name == 'nt' or python_version >= '3.9'",
    ...          {"os_name": "posix", "python_version": "3.13"})
    True
    """

    def value(node: ast.AST) -> tuple[str, bool]:
        if isinstance(node, ast.Name):
            return values[node.id], node.id in VERSION_NAMES
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return node.value, False
        raise ValueError

    def holds(node: ast.AST) -> bool:
        if isinstance(node, ast.BoolOp):
            results = [holds(part) for part in node.values]
            return any(results) if isinstance(node.op, ast.Or) else all(results)
        if not isinstance(node, ast.Compare) or len(node.ops) != 1:
            raise ValueError
        (left, one), (right, other) = value(node.left), value(node.comparators[0])
        if isinstance(node.left, ast.Name) and node.left.id == "extra":
            left, right = normalize(left), normalize(right)
        return _compare(node.ops[0], left, right, versions=one or other)

    try:
        return holds(ast.parse(marker.strip(), mode="eval").body)
    except (SyntaxError, ValueError, KeyError):
        return True


def _compare(operator: ast.cmpop, left: str, right: str, *, versions: bool) -> bool:
    if isinstance(operator, ast.In | ast.NotIn):
        return (left in right) == isinstance(operator, ast.In)
    if versions and right.endswith(".*"):
        same = f"{left}.".startswith(right[:-1])
        return same == isinstance(operator, ast.Eq)
    if versions:
        return _holds(operator, _version(left), _version(right))
    return _holds(operator, left, right)


Ordered = TypeVar("Ordered", str, tuple[int, ...])


def _holds(operator: ast.cmpop, left: Ordered, right: Ordered) -> bool:
    match operator:
        case ast.Eq():
            return left == right
        case ast.NotEq():
            return left != right
        case ast.Lt():
            return left < right
        case ast.LtE():
            return left <= right
        case ast.Gt():
            return left > right
        case ast.GtE():
            return left >= right
        case _:
            raise ValueError


def _version(text: str) -> tuple[int, ...]:
    """Return the numbers of a version, where 3.13 and 3.13.0 are the same."""
    numbers = [int(part) for part in re.findall(r"\d+", text)]
    while numbers and not numbers[-1]:
        numbers.pop()
    return tuple(numbers)


def normalize(name: str) -> str:
    """Write the name of a package as an index does."""
    return re.sub(r"[-_.]+", "-", name.strip()).lower()


def _ask_pip(
    wheel: Path, extras: Collection[str], index_url: str | None
) -> dict[str, Any]:
    """Return the report of what pip would install."""
    name = wheel.name.split("-")[0]
    chosen = f"[{','.join(extras)}]" if extras else ""
    with tempfile.TemporaryDirectory(prefix="slimify-") as directory:
        report = Path(directory, "report.json")
        step("Asking pip what it would install")
        output = _run_pip(
            "install",
            "--dry-run",
            "--ignore-installed",
            f"--report={report}",
            f"{name}{chosen} @ {wheel.as_uri()}",
            index_url=index_url,
        )
        if missing := re.search(r"does not provide the extra '([^']*)'", output):
            msg = f"the wheel has no extra called {missing[1]!r}"
            raise DependencyError(msg)
        content: dict[str, Any] = json.loads(report.read_text(encoding="utf-8"))
    for item in content["install"]:
        name, version = item["metadata"]["name"], item["metadata"]["version"]
        url = redact(item["download_info"]["url"])
        _LOG.debug("pip chose %s %s from %s", name, version, url)
    return content


def download_wheel(
    requirement: str, directory: Path, *, index_url: str | None = None
) -> Path:
    """Download the wheel of a package, such as `rich` or `rich==15.0.0`.

    It is the one that pip would install here, from the package index at `index_url` or
    else the one that pip is set up for. `directory` has to be empty.

    Raises `DependencyError` if there is none.
    """
    if not re.fullmatch(r"\w[\w.-]*\s*([<>=!~]=?=?[\w.*+!<>=~, -]+)?", requirement):
        msg = f"{requirement!r} is not the name of a package, use for example rich"
        raise DependencyError(msg)
    step(f"Downloading {requirement}")
    _download(directory, [requirement], index_url)
    [wheel] = directory.glob("*.whl")
    return wheel


def install_dependencies(
    wheel: str | os.PathLike[str], directory: Path, *, index_url: str | None = None
) -> None:
    """Install what a wheel needs in a directory, but not the wheel itself.

    `verify_wheel` can use that directory. The packages are the ones that pip would
    install here, from the package index at `index_url` or else the one that pip is
    set up for.

    Raises `DependencyError` if that fails.
    """
    wheel = Path(wheel).resolve()
    root = normalize(wheel.name.split("-")[0])
    # With the wheel itself next to them, Python could find a file there that is missing
    # in the slimmed wheel, and nobody would notice.
    requirements = [
        _pinned(item)
        for item in _ask_pip(wheel, (), index_url)["install"]
        if normalize(item["metadata"]["name"]) != root
    ]
    if requirements:
        step(f"Installing {len(requirements)} packages to import the modules")
        # Someone can have set pip up for another place, and pip refuses to take two.
        options = ("--no-deps", "--no-user", "--prefix=", f"--target={directory}")
        _run_pip("install", *options, *requirements, index_url=index_url)


def _download(
    directory: Path, requirements: Iterable[str], index_url: str | None
) -> None:
    options = ("--no-deps", f"--dest={directory}")
    _run_pip("download", *options, *requirements, index_url=index_url)


def find_pip() -> list[str]:
    """Return the command that starts pip, or raise an error."""
    if importlib.util.find_spec("pip") is not None:
        return [sys.executable, "-m", "pip"]
    if uv := shutil.which("uv"):
        return [uv, "tool", "run", "--python", sys.executable, "pip"]
    msg = "looking up packages needs pip or uv, install one of them"
    raise DependencyError(msg)


def _run_pip(command: str, *arguments: str, index_url: str | None) -> str:
    """Run pip or raise an error, and return what it printed."""
    environment = dict(os.environ)
    if index_url is not None:
        # Everyone on the computer can see the arguments of a program, but not its
        # environment. So an address that holds a password doesn't become an option.
        environment["PIP_INDEX_URL"] = index_url
    code, output = run(
        [
            *find_pip(),
            command,
            # Building a package would run its code.
            "--only-binary=:all:",
            "--disable-pip-version-check",
            # With FORCE_COLOR, the codes for colours would end up in our messages.
            "--no-color",
            # The rest is about where pip looked, which only the log is for.
            *([] if _LOG.isEnabledFor(logging.DEBUG) else ["--quiet"]),
            *arguments,
        ],
        environment,
    )
    if code:
        msg = f"pip can't find what is needed:\n{redact(output)}"
        raise DependencyError(msg)
    return output


def _measure_sizes(
    installed: Mapping[str, Mapping[str, Any]], index_url: str | None
) -> dict[str, int]:
    """Return the size of each download, from the report of pip about them."""
    with ThreadPoolExecutor() as pool:
        urls = [item["download_info"]["url"] for item in installed.values()]
        names = track(installed, "Looking up sizes")
        found = dict(zip(names, pool.map(_download_size, urls), strict=True))
    sizes = {name: size for name, size in found.items() if size is not None}

    # A private index often wants a password, which pip can get from many places: the
    # address, a netrc file, a keyring. Slimify leaves passwords to pip, so that it
    # never has to find or keep one. The price is a download of these files.
    if unknown := installed.keys() - sizes.keys():
        step(f"Downloading {len(unknown)} packages to measure them")
        with tempfile.TemporaryDirectory(prefix="slimify-") as directory:
            requirements = [_pinned(installed[name]) for name in sorted(unknown)]
            _download(Path(directory), requirements, index_url)
            for path in Path(directory).iterdir():
                sizes[normalize(path.name.split("-")[0])] = path.stat().st_size
    return sizes


def _pinned(item: Mapping[str, Any]) -> str:
    """Return a requirement for exactly the file that pip chose."""
    metadata = item["metadata"]
    if item.get("is_direct"):
        return f"{metadata['name']} @ {item['download_info']['url']}"
    return f"{metadata['name']}=={metadata['version']}"


def _download_size(url: str) -> int | None:
    """Return the size of a file without downloading it, or None if that fails."""
    parts = urllib.parse.urlsplit(url)
    try:
        if parts.scheme == "file":
            return Path(urllib.request.url2pathname(parts.path)).stat().st_size
        # The address comes from pip, which would download from it too.
        # ruff: ignore[suspicious-url-open-usage]
        with urllib.request.urlopen(
            urllib.request.Request(url, method="HEAD"), timeout=TIMEOUT
        ) as response:
            # Some servers answer with a page to sign in, instead of an error.
            if response.headers.get_content_type() == "text/html":
                _LOG.debug("no size for %s: got a web page", redact(url))
                return None
            return int(response.headers["Content-Length"])
    except (OSError, TypeError, ValueError) as error:
        _LOG.debug("no size for %s: %r", redact(url), error)
        return None
