"""Measures how much smaller popular packages can get. `just study` runs this.

The page about it has a date, and stays as it is until someone runs this again. Every
total and every table on that page is worked out from the file that this writes.
"""

import json
import tempfile
import urllib.request
from collections.abc import Mapping
from concurrent.futures import ProcessPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from platform import machine, python_version, system
from statistics import median
from typing import Any

from slimify import __version__
from slimify.dependencies import DependencyError, download_wheel
from slimify.settings import load_settings
from slimify.slimming import slim_wheel

RESULTS = Path(__file__).with_suffix(".json")
PACKAGES = 100
WORTHWHILE = 0.01  # The page counts the packages that get at least 1% smaller

# Each step removes what the one before it does, and more. The home page has the same
# steps for a few packages.
STEPS = {
    "files": {},
    "comments": {"SLIMIFY_COMMENTS": "all"},
    "sections": {"SLIMIFY_COMMENTS": "all", "SLIMIFY_DOCSTRINGS": "sections"},
    "docstrings": {"SLIMIFY_COMMENTS": "all", "SLIMIFY_DOCSTRINGS": "all"},
}
# What is automatic for some wheels would otherwise count as unnecessary files
CODE_STAYS = {"SLIMIFY_CODE": "none"}


def main() -> None:
    """Measure the packages with the most downloads, and write what came out."""
    # Made each month from the public download statistics of PyPI
    with urllib.request.urlopen(
        "https://hugovk.dev/top-pypi-packages/top-pypi-packages.min.json", timeout=60
    ) as response:
        popular = json.load(response)
    with ProcessPoolExecutor() as pool:
        packages = list(pool.map(measure, popular["rows"][:PACKAGES]))
    results = {
        "measured": datetime.now(UTC).date().isoformat(),
        "downloads_updated": popular["last_update"].split()[0],
        "slimify": __version__,
        "environment": f"Python {python_version()} on {system()} {machine()}",
        "packages": packages,
    }
    RESULTS.write_text(json.dumps(results, indent=1) + "\n", encoding="utf-8")


def measure(popular: Mapping[str, Any]) -> dict[str, Any]:
    """Return the size of a wheel in bytes, before and after each step."""
    name = popular["project"]
    package = {"name": name, "downloads": popular["download_count"]}
    with tempfile.TemporaryDirectory() as directory:
        try:
            wheel = download_wheel(name, Path(directory))
        except DependencyError:
            # Nothing to slim, but the page has to say how many are left out
            return package
        package |= {"wheel": wheel.name, "size": wheel.stat().st_size}
        for step, environ in STEPS.items():
            # In that directory are no settings, so only those of the step count
            settings = load_settings(
                directory=Path(directory), environ=environ | CODE_STAYS
            )
            report = slim_wheel(wheel, settings=settings)
            package[step] = report.new_size
            # Slimify also compresses what stays again, often better than the original.
            # With this, the page can tell the two apart.
            package["unnecessary"] = sum(file.savings for file in report.removed)
    return package


def read_results() -> dict[str, Any]:
    """Return the results with what the page needs: shares, traffic and totals."""
    results = json.loads(RESULTS.read_text(encoding="utf-8"))
    packages = [package for package in results["packages"] if "wheel" in package]
    for package in packages:
        size, downloads = package["size"], package["downloads"]
        package["version"] = package["wheel"].split("-")[1]
        package["traffic"] = size * downloads
        package["shares"] = {step: 1 - package[step] / size for step in STEPS}
        package["saved"] = {step: (size - package[step]) * downloads for step in STEPS}
    traffic = sum(package["traffic"] for package in packages)
    steps = {}
    for step in STEPS:
        shares = [package["shares"][step] for package in packages]
        saved = sum(package["saved"][step] for package in packages)
        steps[step] = {
            "median": median(shares),
            "helped": sum(share >= WORTHWHILE for share in shares),
            "saved": saved,
            "share": saved / traffic,
        }
    removed = sum(package["unnecessary"] * package["downloads"] for package in packages)
    by_savings = sorted(packages, key=lambda p: p["saved"]["files"], reverse=True)
    return results | {
        "without_wheel": len(results["packages"]) - len(packages),
        "packages": packages,
        "by_savings": by_savings,
        "traffic": traffic,
        "steps": steps,
        "recompressed": 1 - removed / steps["files"]["saved"],
    }
