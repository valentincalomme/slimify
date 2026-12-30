"""Tests for the conditions in the requirements of a package."""

import pytest
from pip._vendor.packaging.markers import Marker

from slimify.dependencies import (
    _applies,
    _Edges,
)

ENVIRONMENTS = [
    {
        "implementation_name": "cpython",
        "os_name": "posix",
        "platform_machine": "x86_64",
        "platform_python_implementation": "CPython",
        "platform_system": system,
        "python_full_version": f"{version}.1",
        "python_version": version,
        "sys_platform": platform,
        "extra": extra,
    }
    for system, platform in (("Linux", "linux"), ("Windows", "win32"))
    for version in ("3.9", "3.13")
    for extra in ("", "dev-tools")
]


MARKERS = [
    "python_version < '3.10'",
    'python_version>="3.10"',
    "python_version == '3.*'",
    "python_version != '3.9.*'",
    "python_version == '3.1.*'",
    "python_version > '3.9'",
    "python_version >= '3.9'",
    "python_full_version > '3.13.0'",
    "'3.10' <= python_version",
    "python_version in '3.9 3.10'",
    "sys_platform == 'win32' or extra == 'dev_tools'",
    "(sys_platform != 'win32' and python_version < '3.13') and extra == ''",
    "platform_system not in 'Windows Darwin'",
    "extra == 'Dev.Tools'",
    "platform_python_implementation != 'PyPy'",
]


class TestConditions:
    """Slimify reads conditions of requirements itself, and has to agree with pip."""

    @pytest.mark.parametrize("marker", MARKERS)
    def test_mean_the_same_as_for_pip(self, marker: str) -> None:
        """Conditions are read without a library, so compare with the real one."""
        for values in ENVIRONMENTS:
            expected = Marker(marker).evaluate(values)
            assert _applies(marker, values) == expected, f"pip says {expected}"

    @pytest.mark.parametrize(
        "marker",
        [
            "python_version ~= '3.9'",
            "os_name is 'x'",
            "os_name == f()",
            "unknown == 'x'",
            "os_name",
            "x ==",
            "f()",
        ],
    )
    def test_count_if_they_can_not_be_read(self, marker: str) -> None:
        """Pip chose what to install, so when in doubt it is needed."""
        for values in ENVIRONMENTS:
            assert _applies(marker, values), f"it was left out with {values}"

    def test_of_an_extra_are_for_that_extra_only(
        self, subtests: pytest.Subtests
    ) -> None:
        """The requirements that come after them are read too."""
        requirements = {
            "app": ["one; extra == 'x'", "two; os_name == 'nt'", "three"],
            "one": [],
            "two": [],
            "three": [],
        }
        edges = _Edges(requirements, {"os_name": "posix"})
        with subtests.test("without the extra"):
            assert list(edges.of(("app", ""))) == [("three", "")]
        with subtests.test("with the extra"):
            needed = [("app", ""), ("one", ""), ("three", "")]
            assert list(edges.of(("app", "x"))) == needed

    def test_skips_requirements_that_were_not_chosen(
        self, subtests: pytest.Subtests
    ) -> None:
        """Pip decides, so what it leaves out or what can't be read doesn't count."""
        requirements = {
            "app": ["@ nothing", "Other[Fast_One, ,b]", "absent"],
            "other": [],
        }
        edges = _Edges(requirements, {})
        with subtests.test("requirements of a package that was chosen"):
            assert list(edges.of(("app", ""))) == [
                ("other", ""),
                ("other", "fast-one"),
                ("other", "b"),
            ]
        with subtests.test("extra of a package that was not"):
            assert list(edges.of(("unknown", "x"))) == [("unknown", "")]
