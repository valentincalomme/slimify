"""Slim packages from PyPI, and run their own test suites against the result."""

import hashlib
import tarfile
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

from slimify.settings import Settings
from slimify.slimming import slim_wheel
from slimify.verification import verify_wheel
from tests.e2e.conftest import Environment, run_python

HOST = "https://files.pythonhosted.org/packages"


@dataclass(frozen=True)
class Package:
    """A release of a package, pinned by hash because its code is run."""

    module: str
    wheel: tuple[str, str]
    source: tuple[str, str]
    tests: tuple[str, ...]
    """What to run from the source distribution."""
    skipped: tuple[str, ...] = ()
    """Tests that take up to minutes, for reasons that slimming can't change."""


PACKAGES = [
    Package(
        # Makes help pages from docstrings.
        module="click",
        wheel=(
            (
                "31/7d/164b7ffc8624fe9efb4221bf9af485d5c1e41b9ae118045d2b6dc5457d8b/"
                "click-8.5.1-py3-none-any.whl"
            ),
            "8bb5376d2006950386f8c6427613334a2acadc5f559cb80e638d00b4df957e37",
        ),
        source=(
            (
                "45/37/edbf1b0707709013c0cf2e8317e03d97ed29bf4cac709fe328904ae92a38/"
                "click-8.5.1.tar.gz"
            ),
            "9bbfada76703fd1d784b83eea012e3e8c6a001a876543ef104fa56aaaeb072b4",
        ),
        tests=(
            "tests/test_arguments.py",
            "tests/test_basic.py",
            "tests/test_commands.py",
            "tests/test_formatting.py",
            "tests/test_testing.py",
        ),
    ),
    Package(
        # More than half of it is docstrings.
        module="more_itertools",
        wheel=(
            (
                "5d/57/3c4b1c6f2e0cc29ba023802458ea3d2a996f87085559e4a5f2192d549532/"
                "more_itertools-11.2.1-py3-none-any.whl"
            ),
            "35a7377edd1dd6608dcb2cdf534ded55ea32d49448875ad042cd3f879fb1ded0",
        ),
        source=(
            (
                "52/b8/c63995bebbb9ac9c059350e0fb8c82c2420c85aeca7d34e40aecf3df9281/"
                "more_itertools-11.2.1.tar.gz"
            ),
            "cbf08fd0af284dc69718b9b76a8e6203df624d70209ea511e4219d350c856f63",
        ),
        tests=("tests",),
        skipped=("test_concurrent_consumers", "test_lcg_mitigation", "test_primes"),
    ),
    Package(
        module="tabulate",
        wheel=(
            (
                "99/55/db07de81b5c630da5cbf5c7df646580ca26dfaefa593667fc6f2fe016d2e/"
                "tabulate-0.10.0-py3-none-any.whl"
            ),
            "f0b0622e567335c8fabaaa659f1b33bcb6ddfe2e496071b743aa113f8774f2d3",
        ),
        source=(
            (
                "46/58/8c37dea7bbf769b20d58e7ace7e5edfe65b849442b00ffcdd56be88697c6/"
                "tabulate-0.10.0.tar.gz"
            ),
            "e2cfde8f79420f6deeffdeda9aaec3b6bc5abce947655d17ac662b126e48a60d",
        ),
        tests=("test",),
    ),
]


def download(file: tuple[str, str], directory: Path) -> Path:
    """Download a file from PyPI, and check that it is the expected one."""
    location, expected = file
    data = b""
    for attempt in range(3):
        try:
            with urllib.request.urlopen(f"{HOST}/{location}", timeout=60) as response:
                data = response.read()
            break
        except urllib.error.URLError:
            # The network of a CI runner is sometimes gone for a moment.
            if attempt == 2:
                raise
            time.sleep(5)
    assert hashlib.sha256(data).hexdigest() == expected, f"{location} is another file"
    path = directory / location.rsplit("/", 1)[1]
    path.write_bytes(data)
    return path


def run_tests(package: Package, site: Path, source: Path) -> dict[str, str]:
    """Run the tests of a package, and return the outcome of each."""
    origin = run_python(
        site, "-c", f"import {package.module} as m; print(m.__file__)"
    ).strip()
    assert Path(origin).is_relative_to(site), "another copy was tested"

    report = site / "report.xml"
    options = ["-q", "-p", "no:cacheprovider", f"--junitxml={report}"]
    if package.skipped:
        options += ["-k", f"not ({' or '.join(package.skipped)})"]
    paths = [source / path for path in package.tests]
    # Some tests fail without the original too, for example for lack of a tool.
    run_python(site, "-m", "pytest", *options, "--rootdir", source, *paths, check=False)
    return {
        f"{case.get('classname')}::{case.get('name')}": ",".join(
            child.tag for child in case if child.tag in {"failure", "error", "skipped"}
        )
        for case in ET.parse(report).iter("testcase")
    }


@pytest.mark.slow
@pytest.mark.network
@pytest.mark.parametrize("package", PACKAGES, ids=lambda package: package.module)
def test_own_tests_give_the_same_result(
    tmp_path: Path,
    environment: Environment,
    package: Package,
    subtests: pytest.Subtests,
) -> None:
    """With everything removed that slimify can remove, each test does the same."""
    wheel = download(package.wheel, tmp_path)
    settings = Settings(comments=("all",), docstrings=("all",))
    report = slim_wheel(wheel, tmp_path / "slimmed", settings)
    assert report.output is not None, "no wheel was written"
    with subtests.test("the wheel is much smaller"):
        assert report.savings_percent > 10
    with subtests.test("no module was skipped"):
        assert report.skipped == ()
    with subtests.test("every module does the same"):
        assert verify_wheel(wheel, report.output).differences == ()

    with tarfile.open(download(package.source, tmp_path)) as archive:
        archive.extractall(tmp_path / "source", filter="data")
    [source] = (tmp_path / "source").iterdir()

    sites = [tmp_path / "site-before", tmp_path / "site-after"]
    for site, file in zip(sites, (wheel, report.output), strict=True):
        environment.pip("install", "--no-deps", "--target", site, file)
    with ThreadPoolExecutor() as pool:
        before, after = pool.map(lambda site: run_tests(package, site, source), sites)
    assert list(before.values()).count("") > 100, "too few tests pass to compare"
    assert after == before, "these tests give another result after slimming"
