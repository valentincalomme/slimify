"""Find out which docstrings and files a package can't do without, and why."""

import logging
import os
import tempfile
from collections.abc import Callable, Collection, Container, Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from slimify._log import run
from slimify._progress import step
from slimify._source import CannotSlimError, find_docstrings
from slimify.inspection import WheelContents, open_wheel
from slimify.settings import Settings
from slimify.slimming import CODE, COMMENTS, Item, SlimReport, slim_module, slim_wheel
from slimify.verification import (
    Outcome,
    compare_outcomes,
    environment_for,
    import_modules,
    importable_names,
)

__all__ = ["Diagnosis", "DiagnosisError", "Need", "Problem", "diagnose_wheel"]

_LOG = logging.getLogger(__name__)

# An error, because a command could still succeed with modules that are only empty.
EMPTIED = b'raise ImportError("slimify emptied this module")\n'


class DiagnosisError(Exception):
    """There is no way to tell whether the package still works."""


@dataclass(frozen=True)
class Problem:
    """What goes wrong when something is removed."""

    message: str
    module: str | None = None
    """The module that can't be imported, or None if the command failed."""
    path: str | None = None
    """The file in the wheel where it goes wrong, if that is known."""
    line: int | None = None
    code: str = ""
    """The text of that line."""


@dataclass(frozen=True)
class Need:
    """Something that has to stay."""

    item: Item
    problem: Problem


@dataclass(frozen=True)
class Diagnosis:
    """What a package needs of all that could be removed from its wheel."""

    tried: tuple[Item, ...]
    needs: tuple[Need, ...]
    report: SlimReport
    """The wheel without everything that is not needed."""
    size_without_needs: int
    """How large the wheel would be if nothing were needed, in bytes."""
    not_importable: tuple[str, ...]
    """Modules that were not checked, because the original can't be imported."""


def diagnose_wheel(
    wheel: str | os.PathLike[str],
    output_directory: str | os.PathLike[str] | None = None,
    settings: Settings | None = None,
    command: str | None = None,
    on_need: Callable[[Need], None] | None = None,
) -> Diagnosis:
    """Find what breaks a package when it is removed, and slim the wheel without that.

    This removes what the settings ask for, and imports every module. If that fails,
    it searches for what has to stay. With `command`, for example `pytest`, that
    has to succeed too. It runs in a shell, and finds the unpacked wheel through
    `PYTHONPATH`.

    `on_need` is called for each thing that is found, since a search can take long.

    This runs the code of the package, whose dependencies have to be installed.

    Raises `DiagnosisError` if the original doesn't work here, `InvalidWheelError`
    if the file is not a wheel, and `OSError` if a file can't be read or written.
    """
    settings = settings or Settings()
    needs: list[Need] = []
    not_importable: tuple[str, ...] = ()
    with (
        tempfile.TemporaryDirectory(
            prefix="slimify-", ignore_cleanup_errors=True
        ) as directory,
        open_wheel(wheel, settings) as contents,
    ):
        contents.archive.extractall(directory)
        # Error messages hold the real path, which is another one on macOS.
        trial = _Trial(Path(directory).resolve(), contents, settings)
        if trial.items:
            checks = _Checks(trial, command)
            not_importable = checks.not_importable
            for need in _search(trial, checks):
                needs.append(need)
                if on_need:
                    on_need(need)
        tried = trial.items

    report = slim_wheel(wheel, output_directory, settings, [n.item for n in needs])
    smallest = slim_wheel(wheel, None, settings).new_size if needs else report.new_size
    return Diagnosis(tried, tuple(needs), report, smallest, not_importable)


class _Trial:
    """An unpacked wheel, from which things can be removed and put back."""

    def __init__(self, site: Path, contents: WheelContents, settings: Settings) -> None:
        self.site = site
        self.target = contents.target
        self.removed: set[Item] = set()
        flagged = [file.path for file in contents.report().flagged]
        self.paths: dict[str, PurePosixPath] = {
            name: contents.installed[name]
            for name in contents.python_files
            if name not in contents.kept and name not in flagged
        }
        self.settings: dict[str, Settings] = {
            name: settings.for_file(path) for name, path in self.paths.items()
        }
        self.sources = {
            name: contents.archive.read(name) for name in [*self.paths, *flagged]
        }
        self.originals = {
            name: contents.archive.read(name) for name in contents.python_files
        }
        self.items = tuple(
            [Item(name) for name in flagged]
            + [item for name in self.paths for item in self._find_items(name)]
        )
        self.by_path: dict[str, set[Item]] = {}
        for item in self.items:
            self.by_path.setdefault(item.path, set()).add(item)
        self.modules = sorted(
            module
            for module in importable_names(contents)
            if contents.modules[module] not in flagged
        )

    def _find_items(self, name: str) -> Iterator[Item]:
        settings = self.settings[name]
        if not settings.changes_code:
            return
        source, path = self.sources[name], self.paths[name]
        if self._slim(name, ()) == source:
            return
        docstrings = find_docstrings(source, settings, path)
        for part, other in ((COMMENTS, CODE), (CODE, COMMENTS)):
            if self._slim(name, {*docstrings, other}) != source:
                yield Item(name, part)
        for line, owner in docstrings.items():
            yield Item(name, line, owner)

    def remove(self, items: Iterable[Item]) -> None:
        """Remove these things, and put everything else back."""
        wanted = set(items)
        _LOG.debug("trying without %d of %d things", len(wanted), len(self.items))
        step(f"Trying without {len(wanted)} of {len(self.items)} things")
        for name in {item.path for item in wanted ^ self.removed}:
            here = self.by_path[name]
            path = self.site / name
            if Item(name) in wanted:
                path.unlink()
            elif Item(name) in here:
                path.write_bytes(self.sources[name])
            else:
                needed = {i.line for i in here - wanted if i.line is not None}
                path.write_bytes(self._slim(name, needed))
        self.removed = wanted

    def _slim(self, name: str, needed: Container[int]) -> bytes:
        source, settings = self.sources[name], self.settings[name]
        try:
            return slim_module(source, settings, self.paths[name], needed, self.target)
        except CannotSlimError:
            return source

    def empty(self, *, empty: bool) -> None:
        """Make every module fail, or put them back."""
        for name, source in self.originals.items():
            (self.site / name).write_bytes(EMPTIED if empty else source)

    def line(self, path: str, number: int) -> str:
        """Return a line of a module, as it is in the wheel."""
        lines = self.originals.get(path, b"").decode(errors="replace").splitlines()
        return lines[number - 1].strip() if 0 < number <= len(lines) else ""


class _Checks:
    """The ways to tell whether the package works as it did before."""

    def __init__(self, trial: _Trial, command: str | None) -> None:
        self.trial = trial
        self.command = command
        step(f"Importing {len(trial.modules)} modules")
        outcomes = import_modules(trial.site, trial.modules)
        self.before: dict[str, Outcome] = {
            module: outcome
            for module, outcome in outcomes.items()
            if outcome.problem is None
        }
        self.not_importable = tuple(m for m in outcomes if m not in self.before)
        if command is None:
            if not self.before:
                msg = "no module can be imported, are the dependencies installed?"
                raise DiagnosisError(msg)
            return
        step("Running the command with the original wheel")
        if problem := self.run_command():
            msg = f"the command fails with the original wheel too: {problem.message}"
            raise DiagnosisError(msg)
        trial.empty(empty=True)
        ignored = self.run_command() is None
        trial.empty(empty=False)
        if ignored:
            msg = (
                "the command also succeeds when every module of the wheel is broken, "
                "so it doesn't use the wheel; does it find the source first?"
            )
            raise DiagnosisError(msg)

    def import_all(self) -> Problem | None:
        """Return the first problem with importing any module."""
        return self.import_these(tuple(self.before))

    def import_these(self, modules: Collection[str]) -> Problem | None:
        """Return the first problem with importing one of these modules."""
        outcomes = import_modules(self.trial.site, modules)
        for module in modules:
            new = outcomes[module]
            if message := compare_outcomes(self.before[module], new):
                if new.place is None:
                    return Problem(message, module)
                path, line = new.place
                code = self.trial.line(path, line)
                return Problem(message, module, path, line, code)
        return None

    def run_command(self) -> Problem | None:
        """Return the problem if the command fails."""
        if self.command is None:
            return None
        # The user wrote this command, to be run on their own computer.
        code, output = run(self.command, environment_for(self.trial.site))
        if not code:
            return None
        lines = [line.strip() for line in output.splitlines() if line.strip()]
        # Pytest names the test that failed on such a line.
        named = [line for line in lines if line.startswith(("FAILED ", "ERROR "))]
        last = lines[-1:] or [f"exit code {code}"]
        return Problem((named or last)[0])


Check = Callable[[], Problem | None]


def _search(trial: _Trial, checks: _Checks) -> Iterator[Need]:
    """Yield what has to stay, until the package works without all the rest."""
    # Trying one thing at a time would import the package once for each of them. See
    # also
    # https://valentincalomme.github.io/slimify/contributing/decisions/#search-for-what-is-needed
    left = list(trial.items)
    while True:
        trial.remove(left)
        check: Check = checks.import_all
        problem = check()
        if problem is None:
            check = checks.run_command
            problem = check()
        if problem is None:
            return
        if problem.module is not None:
            check = _narrow(trial, checks, left, problem.module)

        # Without the first `works` things it works, without the first `fails` not.
        works = 0
        while problem is not None:
            fails = len(left)
            while fails - works > 1:
                middle = (works + fails) // 2
                trial.remove(left[:middle])
                if found := check():
                    fails, problem = middle, found
                else:
                    works = middle
            need = Need(left.pop(fails - 1), problem)
            _LOG.debug("needed: %s, because of: %s", need.item, need.problem)
            yield need
            trial.remove(left)
            problem = check()


def _narrow(trial: _Trial, checks: _Checks, left: Iterable[Item], module: str) -> Check:
    """Return a check that imports one module, if that shows the problem too."""

    def check() -> Problem | None:
        return checks.import_these([module])

    trial.remove([])
    works = check() is None
    trial.remove(left)
    return check if works and check() else checks.import_all
