"""Slim packages from PyPI twice, which has to be the same as slimming them once."""

from pathlib import Path

import pytest

from slimify.settings import Settings
from slimify.slimming import slim_wheel
from tests.e2e.test_real_packages import PACKAGES, Package, download


@pytest.mark.network
@pytest.mark.parametrize(
    "settings",
    [
        pytest.param(Settings(), id="files"),
        pytest.param(
            Settings(
                comments=("directives", "todos"), docstrings=("sections", "doctests")
            ),
            id="parts",
        ),
        pytest.param(Settings(comments=("all",), docstrings=("all",)), id="everything"),
    ],
)
@pytest.mark.parametrize("package", PACKAGES, ids=lambda package: package.module)
def test_second_time_changes_nothing(
    tmp_path: Path, package: Package, settings: Settings
) -> None:
    """The wheel stays the same to the byte."""
    first = slim_wheel(download(package.wheel, tmp_path), tmp_path / "first", settings)
    assert first.output is not None
    second = slim_wheel(first.output, tmp_path / "second", settings)
    assert second.output is not None
    assert second.output.read_bytes() == first.output.read_bytes()
