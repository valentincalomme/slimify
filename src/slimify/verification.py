"""Compare two wheels by importing every module of both, and by running a command."""

import json
import logging
import os
import subprocess
import sys
import tempfile
import zipfile
from collections.abc import Collection, Generator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from slimify._log import redact, run
from slimify._progress import step
from slimify.inspection import WheelContents, open_wheel
from slimify.settings import Settings

__all__ = ["Difference", "Verification", "VerificationError", "verify_wheel"]

_LOG = logging.getLogger(__name__)

TIMEOUT = 300

# An error, because a command could still succeed with modules that are only empty.
EMPTIED = b'raise ImportError("slimify emptied this module")\n'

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


class VerificationError(Exception):
    """The command can't tell a good wheel from a bad one."""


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
    command: str | None = None
    """The command that succeeded with the first wheel, if one was given."""
    command_problem: str | None = None
    """What went wrong when the command ran with the second wheel."""

    @property
    def conclusive(self) -> bool:
        """Whether something was compared."""
        # The command can use a Python that has the dependencies while this one doesn't,
        # so it counts without any import.
        return bool(self.compared) or self.command is not None

    @property
    def passed(self) -> bool:
        """Whether something was compared, and all of it is the same."""
        same = not self.differences and self.command_problem is None
        return self.conclusive and same


def verify_wheel(
    before: str | os.PathLike[str],
    after: str | os.PathLike[str],
    dependencies: str | os.PathLike[str] | None = None,
    command: str | None = None,
) -> Verification:
    """Import every module that both wheels have, and compare the results.

    With `command`, for example `pytest`, that has to succeed with both wheels too. It
    runs in a shell, and finds the unpacked wheel through `PYTHONPATH`.

    This runs the code of the package, in the Python environment that slimify runs
    in. The dependencies of the package have to be installed there, or in the
    directory `dependencies`, see `install_dependencies`.

    Raises `VerificationError` if the command fails with the first wheel or doesn't use
    it, `InvalidWheelError` if a file is not a wheel, and `OSError` if it can't be
    opened.
    """
    modules = sorted(_modules(before) & _modules(after))
    problem = None
    with _unpack(before) as old_site, _unpack(after) as new_site:
        step(f"Importing {len(modules)} modules from {Path(before).name}")
        old = import_modules(old_site, modules, dependencies)
        step(f"Importing {len(modules)} modules from the other wheel")
        new = import_modules(new_site, modules, dependencies)
        if command is not None:
            if fault := find_fault(command, old_site, dependencies):
                raise VerificationError(fault)
            step("Running the command with the other wheel")
            problem = run_command(command, new_site, dependencies)

    compared = tuple(m for m in modules if old[m].problem is None)
    problems = {m: compare_outcomes(old[m], new[m]) for m in compared}
    return Verification(
        compared=compared,
        not_importable=tuple(m for m in modules if old[m].problem is not None),
        differences=tuple(Difference(m, text) for m, text in problems.items() if text),
        command=command,
        command_problem=problem,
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


def run_command(
    command: str, site: Path, dependencies: str | os.PathLike[str] | None = None
) -> str | None:
    """Run a command with an unpacked wheel, and return what went wrong, if anything."""
    # The user wrote this command, to be run on their own computer.
    code, output = run(command, environment_for(site, dependencies))
    if not code:
        return None
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    # Pytest names the test that failed on such a line.
    named = [line for line in lines if line.startswith(("FAILED ", "ERROR "))]
    last = lines[-1:] or [f"exit code {code}"]
    return (named or last)[0]


def find_fault(
    command: str, site: Path, dependencies: str | os.PathLike[str] | None = None
) -> str | None:
    """Return why a command can't tell whether the original wheel works, if so.

    It has to succeed with that wheel, and fail when every module in it is broken.
    Without the second check, tests that import the source instead would always pass.
    """
    step("Running the command with the original wheel")
    if problem := run_command(command, site, dependencies):
        return f"the command already fails with the original wheel: {problem}"
    step("Checking that the command uses the wheel")
    originals = {path: path.read_bytes() for path in site.rglob("*.py")}
    for path in originals:
        path.write_bytes(EMPTIED)
    ignored = run_command(command, site, dependencies) is None
    for path, source in originals.items():
        path.write_bytes(source)
    if ignored:
        return (
            "the command also succeeds when every module of the wheel is broken, "
            "so it doesn't use the wheel; does it find the source first?"
        )
    return None


@contextmanager
def _unpack(wheel: str | os.PathLike[str]) -> Generator[Path]:
    with tempfile.TemporaryDirectory(
        prefix="slimify-", ignore_cleanup_errors=True
    ) as directory:
        with zipfile.ZipFile(wheel) as archive:
            archive.extractall(directory)
        yield Path(directory)


def _modules(wheel: str | os.PathLike[str]) -> set[str]:
    with open_wheel(wheel, Settings()) as contents:
        return importable_names(contents)
