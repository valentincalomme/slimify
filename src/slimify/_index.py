"""Finds the releases of a package in an index, with a wheel and a date for each."""

# pip can't tell this, because it only knows releases that can be installed here:
# https://valentincalomme.github.io/slimify/contributing/decisions/#ask-the-index-about-earlier-releases

import ast
import base64
import json
import logging
import platform
import re
import shutil
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Collection, Generator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from http import HTTPStatus
from http.client import HTTPException, HTTPResponse
from pathlib import Path

from slimify._log import redact, run
from slimify._progress import step
from slimify.dependencies import TIMEOUT, DependencyError, find_pip, normalize

_LOG = logging.getLogger(__name__)

PYPI = "https://pypi.org/simple"
JSON = "application/vnd.pypi.simple.v1+json"
FINAL = re.compile(r"(?:(\d+)!)?v?(\d+(?:\.\d+)*)(?:[._]?post[._]?(\d+))?")
# How the systems are called in the name of a wheel, if that isn't `sys.platform`
SYSTEMS = {"darwin": "macosx", "win32": "win"}
UNKNOWN = datetime.min.replace(tzinfo=UTC)


@dataclass(frozen=True)
class Download:
    """The wheel that stands for a release."""

    version: str
    wheel: str
    url: str
    released: datetime | None
    """None if the index doesn't tell."""


class Index:
    """A package index, and how to sign in there."""

    def __init__(self, url: str) -> None:
        parts = urllib.parse.urlsplit(url)
        login, _, host = parts.netloc.rpartition("@")
        self.url = parts._replace(netloc=host).geturl().rstrip("/")
        self.server = (parts.scheme, host)
        user, _, password = map(urllib.parse.unquote, login.partition(":"))
        self.login = base64.b64encode(f"{user}:{password}".encode()).decode()
        self.has_login = bool(login)

    def find_releases(self, package: str) -> list[Download]:
        """Return the releases that have a wheel for this system, oldest first.

        Raises `DependencyError` if there are none, or if the index can't tell.
        """
        step(f"Looking up the releases of {package}")
        address = f"{self.url}/{normalize(package)}/"
        with self._open(address, JSON) as response:
            if response.headers.get_content_type() != JSON:
                msg = "the index doesn't list its files as JSON, so there are no dates"
                raise DependencyError(msg)
            files = json.load(response)["files"]
        releases: dict[str, list[Download]] = {}
        for file in files:
            parts = file["filename"].removesuffix(".whl").split("-")
            # A yanked file was taken back, often because something is wrong with it.
            if file.get("yanked") or len(parts) not in {5, 6} or not _fits(parts[-1]):
                continue
            download = Download(
                version=parts[1],
                wheel=file["filename"],
                url=urllib.parse.urljoin(address, file["url"]),
                released=_read_time(file.get("upload-time")),
            )
            releases.setdefault(download.version, []).append(download)
        if not releases:
            msg = f"no release of {package} has a wheel for this system"
            raise DependencyError(msg)
        chosen = []
        for wheels in releases.values():
            # Some projects add a wheel for a new version of Python much later.
            dates = [file.released for file in wheels if file.released is not None]
            first = min(dates, default=None)
            chosen.append(replace(max(wheels, key=_rank), released=first))
        return _in_order(chosen)

    def download(self, file: Download, directory: Path) -> Path:
        """Write the wheel of a release to a directory."""
        path = directory / file.wheel
        with self._open(file.url) as response, path.open("wb") as output:
            shutil.copyfileobj(response, output)
        return path

    @contextmanager
    def _open(self, url: str, accept: str = "*/*") -> Generator[HTTPResponse]:
        """Open an address, and turn what can go wrong into a `DependencyError`."""
        parts = urllib.parse.urlsplit(url)
        if parts.scheme not in {"http", "https"}:
            # An index could otherwise make slimify read a file of this computer.
            msg = f"{redact(url)} is not on a server, which the releases have to be"
            raise DependencyError(msg)
        # The scheme was checked above.
        # ruff: ignore[suspicious-url-open-usage]
        request = urllib.request.Request(url, headers={"Accept": accept})
        if self.has_login and (parts.scheme, parts.netloc) == self.server:
            # Unredirected, so that another server never gets the password.
            request.add_unredirected_header("Authorization", f"Basic {self.login}")
        _LOG.debug("opening %s", redact(url))
        try:
            # The scheme was checked above.
            # ruff: ignore[suspicious-url-open-usage]
            with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
                yield response
        except urllib.error.HTTPError as error:
            # It is an open file too.
            error.close()
            msg = f"the index has no such page: {redact(url)}"
            if error.code in {HTTPStatus.UNAUTHORIZED, HTTPStatus.FORBIDDEN}:
                msg = (
                    "the index asks for a password, set SLIMIFY_INDEX_URL to the "
                    "address with the password"
                )
            elif error.code != HTTPStatus.NOT_FOUND:
                msg = f"the index gave an error: {error}"
            raise DependencyError(msg) from error
        except (OSError, HTTPException) as error:
            msg = f"the index can't be reached: {redact(str(error))}"
            raise DependencyError(msg) from error


def find_index_url() -> str:
    """Return the address of the index that pip is set up for."""
    _, output = run([*find_pip(), "config", "list"])
    lines = re.findall(
        r"^(global|download|:env:)\.index-url=('.*'|\".*\")\s*$", output, re.MULTILINE
    )
    found = {section: ast.literal_eval(value) for section, value in lines}
    # The order in which pip lets one win over another
    for section in (":env:", "download", "global"):
        if url := found.get(section):
            return str(url)
    return PYPI


def _read_time(text: str | None) -> datetime | None:
    # It is always in UTC: https://peps.python.org/pep-0700/
    return datetime.fromisoformat(text).replace(tzinfo=UTC) if text else None


def _fits(platforms: str) -> bool:
    """Tell whether a wheel is for the system that slimify runs on."""
    system = SYSTEMS.get(sys.platform, sys.platform)
    machines = (platform.machine().lower(), "universal2")
    return platforms == "any" or any(
        system in tag and tag.endswith(machines) for tag in platforms.split(".")
    )


def _rank(file: Download) -> tuple[bool, bool, bool, bool, tuple[int, int], str]:
    """Put the wheel that most people with this system get last."""
    *_, pythons, abi, platforms = file.wheel.removesuffix(".whl").split("-")
    return (
        platforms != "any",  # pip also prefers one with compiled code
        "musllinux" not in platforms,
        not pythons.startswith("pp"),
        not abi.endswith("t"),  # Without the global interpreter lock
        max(
            (int(major), int(minor or 0))
            for major, minor in re.findall(r"[a-z]+(\d)(\d*)", pythons) or [(0, 0)]
        ),
        file.wheel,
    )


def _in_order(files: Collection[Download]) -> list[Download]:
    """Sort releases, and leave out trials and fixes for an older series.

    With 1.26.5 behind 2.0, a line through the sizes would go up and down between two
    series. A package that only has trial releases keeps those.
    """
    ordered = sorted(files, key=lambda file: _order(file.version))
    # If one has no date, only the versions say where it belongs.
    if all(file.released is not None for file in files):
        ordered.sort(key=lambda file: file.released or UNKNOWN)
    finals = [file for file in ordered if FINAL.fullmatch(file.version)]
    found: list[Download] = []
    for file in finals:
        if not found or _order(file.version) > _order(found[-1].version):
            found.append(file)
    return found or ordered


def _order(version: str) -> tuple[int, tuple[int, ...], int]:
    """Return what to sort a version by, which is the same for trials of one release.

    >>> _order("1.10.0"), _order("2.0.post1"), _order("2.0rc1")
    ((0, (1, 10), -1), (0, (2,), 1), (0, (2,), -1))
    """
    match = FINAL.match(version)
    if match is None:
        return 0, (), -1
    epoch, numbers, post = match.groups()
    parts = [int(part) for part in numbers.split(".")]
    while parts and not parts[-1]:
        parts.pop()
    return int(epoch or 0), tuple(parts), int(post) if post else -1
