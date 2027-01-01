"""Measure the releases of a package, as published and slimmed."""

import re
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from slimify._index import Download, Index, find_index_url
from slimify._progress import ignore, listen, track
from slimify.dependencies import DependencyError
from slimify.inspection import InvalidWheelError
from slimify.settings import Settings, UnmatchedPattern
from slimify.slimming import SlimReport, slim_wheel

__all__ = ["History", "Release", "SkippedRelease", "measure_history"]

# Enough to see when something changed, and quick for most packages
RELEASES = 30


@dataclass(frozen=True)
class Release:
    """The size of the wheel of one release."""

    version: str
    released: datetime | None
    """When it was published, in UTC, or None if the index doesn't tell."""
    wheel: str
    """The name of the file that was measured."""
    size: int
    """Size as published, in bytes."""
    new_size: int
    """Size after slimming, in bytes."""

    @property
    def savings_percent(self) -> float:
        """How much smaller slimming makes the wheel, as a percentage of its size."""
        return 100 * (self.size - self.new_size) / self.size


@dataclass(frozen=True)
class SkippedRelease:
    """A release with a wheel that can't be slimmed."""

    version: str
    reason: str


@dataclass(frozen=True)
class History:
    """The sizes of the releases of a package."""

    package: str
    releases: tuple[Release, ...]
    """The ones that were measured, oldest first."""
    total: int
    """How many there are, also if not all were measured."""
    skipped: tuple[SkippedRelease, ...]
    unmatched: tuple[UnmatchedPattern, ...]
    """Patterns in the settings that match no file in any of the releases."""


def measure_history(
    package: str, settings: Settings | None = None, *, limit: int = RELEASES
) -> History:
    """Download the releases of a package, and measure each wheel before and after.

    Nothing is kept or installed, and no code of the package is run. The releases come
    from the index in the settings, or else from the one that pip is set up for. If
    there are more than `limit`, which is at least 1, they are spread evenly, and the
    newest is always there.

    Each release counts with the wheel for the system that slimify runs on, and for the
    newest Python. Left out are trial releases, yanked ones, and a fix for an older
    series after a higher version.

    Raises `DependencyError` if the releases can't be found or downloaded.
    """
    settings = settings or Settings()
    if not re.fullmatch(r"\w[\w.-]*", package):
        msg = f"{package!r} is not the name of a package, use for example rich"
        raise DependencyError(msg)
    index = Index(settings.index_url or find_index_url())
    found = index.find_releases(package)
    releases: list[Release] = []
    skipped: list[SkippedRelease] = []
    reports: list[SlimReport] = []
    for file in track(_spread(found, limit), "Measuring releases"):
        # One at a time, because thirty wheels can be a lot for a disk.
        with tempfile.TemporaryDirectory(prefix="slimify-") as directory:
            wheel = index.download(file, Path(directory))
            try:
                # Otherwise the progress would start again for each of them.
                with listen(ignore):
                    report = slim_wheel(wheel, settings=settings)
            except InvalidWheelError as error:
                skipped.append(SkippedRelease(file.version, str(error)))
                continue
        reports.append(report)
        releases.append(
            Release(
                version=file.version,
                released=file.released,
                wheel=file.wheel,
                size=report.size,
                new_size=report.new_size,
            )
        )
    if not releases:
        msg = f"no release can be measured, {skipped[-1].version}: {skipped[-1].reason}"
        raise DependencyError(msg)
    return History(
        package=package,
        releases=tuple(releases),
        total=len(found),
        skipped=tuple(skipped),
        unmatched=tuple(
            pattern
            for pattern in reports[0].unmatched
            if all(pattern in report.unmatched for report in reports)
        ),
    )


def _spread(releases: Sequence[Download], limit: int) -> Sequence[Download]:
    """Return some of the releases, with the same number left out between them."""
    if len(releases) <= limit:
        return releases
    last = len(releases) - 1
    steps = max(limit - 1, 1)
    return [releases[last - last * n // steps] for n in reversed(range(limit))]
