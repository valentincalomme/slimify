"""Compare two wheels by importing every module of both."""

import json
import logging
import os
import subprocess
import sys
import tempfile
import zipfile
from collections.abc import Collection
from dataclasses import dataclass
from pathlib import Path

from slimify._log import redact
from slimify._progress import step
from slimify.inspection import WheelContents, open_wheel
from slimify.settings import Settings

__all__ = ["Difference", "Verification", "verify_wheel"]

_LOG = logging.getLogger(__name__)

TIMEOUT = 300

# Writes a line before and after each import, so that a crash can be told apart. It
# writes to a file, because the modules can print anything. It catches BaseException,
# because a module can call sys.exit().
IMPORTER = """
import importlib, json, os, sys, traceback, warnings
warnings.simplefilter("ignore")
modules = json.loads(sys.stdin.read())
site = os.path.join(sys.argv[2], "")
# Python adds these to a module with type hints, and nobody imports them.
HINTS = {"__annotate__", "__annotations__", "__conditional_annotations__"}
with open(sys.argv[1], "a", encoding="utf-8") as log:
    for module in modules:
        print(json.dumps([module, "started", None, None]), file=log, flush=True)
        problem = names = place = None
        try:
            found = vars(importlib.import_module(module))
            names = sorted(found.keys() - HINTS)
        except BaseException as error:
            problem = f"{type(error).__name__}: {error}"
            traceback.print_exc()
            for frame in traceback.extract_tb(error.__traceback__):
                if frame.filename.startswith(site):
                    path = os.path.relpath(frame.filename, site)
                    place = [path.replace(os.sep, "/"), frame.lineno]
        print(json.dumps([module, problem, names, place]), file=log, flush=True)
"""


@dataclass(frozen=True)
class Outcome:
    """What happened when a module was imported."""

    problem: str | None
    names: frozenset[str]
    place: tuple[str, int] | None
    """The last line of the wheel that ran before the problem, with its file."""


@dataclass(frozen=True)
class Difference:
    """A module that no longer behaves the same when it is imported."""

    module: str
    problem: str


@dataclass(frozen=True)
class Verification:
    """The result of comparing two wheels."""

    compared: tuple[str, ...]
    """Modules that could be imported from the first wheel and are in both."""
    not_importable: tuple[str, ...]
    """Modules that could not be imported from the first wheel either."""
    differences: tuple[Difference, ...]

    @property
    def passed(self) -> bool:
        """Whether something was compared, and all of it is the same."""
        return bool(self.compared) and not self.differences


def verify_wheel(
    before: str | os.PathLike[str],
    after: str | os.PathLike[str],
    dependencies: str | os.PathLike[str] | None = None,
) -> Verification:
    """Import every module that both wheels have, and compare the results.

    This runs the code of the package, in the Python environment that slimify runs
    in. The dependencies of the package have to be installed there, or in the
    directory `dependencies`, see `install_dependencies`.

    Raises `InvalidWheelError` if a file is not a wheel, and `OSError` if it can't be
    opened.
    """
    modules = sorted(_modules(before) & _modules(after))
    old = _import_all(before, modules, dependencies)
    new = _import_all(after, modules, dependencies)

    compared = tuple(m for m in modules if old[m].problem is None)
    problems = {m: compare_outcomes(old[m], new[m]) for m in compared}
    return Verification(
        compared=compared,
        not_importable=tuple(m for m in modules if old[m].problem is not None),
        differences=tuple(Difference(m, text) for m, text in problems.items() if text),
    )


def importable_names(contents: WheelContents) -> set[str]:
    """Return the modules that can be imported without running the package."""
    return {
        module
        for module in contents.modules
        if all(part.isidentifier() for part in module.split("."))
        and not module.endswith("__main__")
    }


def environment_for(
    site: Path, dependencies: str | os.PathLike[str] | None = None
) -> dict[str, str]:
    """Return an environment in which Python finds the unpacked wheel first."""
    roots = [site, *site.glob("*.data/purelib"), *site.glob("*.data/platlib")]
    installed = "" if dependencies is None else os.fspath(dependencies)
    paths = [*map(str, roots), installed, os.environ.get("PYTHONPATH", "")]
    # Python could take bytecode for a module that changed within the same second, and
    # `diagnose` changes them that fast.
    return {
        **os.environ,
        "PYTHONPATH": os.pathsep.join(filter(None, paths)),
        "PYTHONDONTWRITEBYTECODE": "1",
    }


def import_modules(
    site: Path,
    modules: Collection[str],
    dependencies: str | os.PathLike[str] | None = None,
) -> dict[str, Outcome]:
    """Import modules of an unpacked wheel, in a new Python process."""
    outcomes: dict[str, Outcome] = {}
    with tempfile.TemporaryDirectory(
        prefix="slimify-", ignore_cleanup_errors=True
    ) as directory:
        log, errors = Path(directory, "log"), Path(directory, "errors")
        # After a crash, a new process goes on with the modules that are left.
        while remaining := [m for m in modules if m not in outcomes]:
            log.write_text("", encoding="utf-8")
            failure = "stopped the Python process"
            _LOG.debug("importing %d modules from %s", len(remaining), site)
            try:
                # Not a pipe, which a program that the package starts can keep open.
                with errors.open("wb") as stderr:
                    result = subprocess.run(
                        [sys.executable, "-c", IMPORTER, str(log), str(site)],
                        input=json.dumps(remaining).encode(),
                        stdout=subprocess.DEVNULL,
                        stderr=stderr,
                        cwd=site,
                        env=environment_for(site, dependencies),
                        timeout=TIMEOUT,
                        check=False,
                    )
                _LOG.debug("the imports ended with exit code %d", result.returncode)
            except subprocess.TimeoutExpired:
                failure = "did not finish"
                _LOG.debug("the imports did not finish in %d seconds", TIMEOUT)
            if printed := errors.read_text(encoding="utf-8", errors="replace").strip():
                _LOG.debug("the imports printed these errors:\n%s", redact(printed))
            for line in log.read_text(encoding="utf-8").splitlines():
                module, problem, names, place = json.loads(line)
                if problem == "started":
                    problem = failure
                outcomes[module] = Outcome(
                    problem, frozenset(names or ()), tuple(place) if place else None
                )
            if remaining[0] not in outcomes:
                msg = "Python could not be started to import the modules"
                raise OSError(msg)
    return outcomes


def compare_outcomes(old: Outcome, new: Outcome) -> str | None:
    """Return what went wrong with a module that could be imported before."""
    if new.problem is not None:
        return new.problem
    if missing := sorted(old.names - new.names):
        return f"lost {', '.join(missing)}"
    return None


def _import_all(
    wheel: str | os.PathLike[str],
    modules: Collection[str],
    dependencies: str | os.PathLike[str] | None,
) -> dict[str, Outcome]:
    with tempfile.TemporaryDirectory(
        prefix="slimify-", ignore_cleanup_errors=True
    ) as directory:
        step(f"Importing {len(modules)} modules from {Path(wheel).name}")
        with zipfile.ZipFile(wheel) as archive:
            archive.extractall(directory)
        return import_modules(Path(directory), modules, dependencies)


def _modules(wheel: str | os.PathLike[str]) -> set[str]:
    with open_wheel(wheel, Settings()) as contents:
        return importable_names(contents)
