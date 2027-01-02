"""Tests for finding out where a wheel can be installed."""

import pytest

from slimify._target import (
    EVERY_VERSION,
    LINUX,
    MACOS,
    WINDOWS,
    System,
    find_target,
    narrow,
)


def python(requires: str) -> str:
    """Return METADATA with this for `Requires-Python`."""
    return f"Metadata-Version: 2.1\nName: demo\nRequires-Python: {requires}\n\nText.\n"


class TestVersions:
    """The name of a wheel and its metadata can both rule versions out."""

    @pytest.mark.parametrize(
        ("tags", "lowest", "highest"),
        [
            pytest.param("cp313-cp313-win32", (3, 13), (3, 13), id="one version"),
            pytest.param("cp313-none-any", (3, 13), (3, 13), id="one, without an ABI"),
            pytest.param("cp313-cp313t-win32", (3, 13), (3, 13), id="free-threaded"),
            pytest.param("pp311-pypy311_pp73-win32", (3, 11), (3, 11), id="PyPy"),
            pytest.param("cp311-abi3-win32", (3, 11), (3, 99), id="stable ABI"),
            pytest.param("py311-none-any", (3, 11), (3, 99), id="this and later"),
            pytest.param("cp311.cp312-none-any", (3, 11), (3, 12), id="two versions"),
            pytest.param("py3-none-any", (3, 0), (3, 99), id="Python 3"),
            pytest.param("py2.py3-none-any", (2, 7), (3, 99), id="Python 2 and 3"),
            pytest.param("graalpy242-x-any", (2, 7), (3, 99), id="another Python"),
        ],
    )
    def test_of_the_name(
        self, tags: str, lowest: tuple[int, int], highest: tuple[int, int]
    ) -> None:
        """Installers look at the name, so it can be trusted."""
        versions = find_target(f"demo-1.0-{tags}.whl", "").versions
        assert (min(versions), max(versions)) == (lowest, highest)

    @pytest.mark.parametrize(
        ("requires", "lowest"),
        [
            (">=3.11", (3, 11)),
            (">= 3.11.4, <4", (3, 11)),
            ("~=3.12", (3, 12)),
            ("==3.12.*", (3, 12)),
            (">3.9,!=3.10.*", (3, 9)),
            (">=3", (3, 0)),
            ("<3.14", (3, 0)),
            ("nonsense", (3, 0)),
        ],
    )
    def test_of_the_metadata(self, requires: str, lowest: tuple[int, int]) -> None:
        """Only the lowest version counts, since uv ignores the highest one."""
        versions = find_target("demo-1.0-py3-none-any.whl", python(requires)).versions
        assert (min(versions), max(versions)) == (lowest, (3, 99))

    def test_of_a_file_with_another_name(self) -> None:
        """Without tags, it could be for every version and system."""
        target = find_target("demo.whl", "")
        assert (target.versions, target.systems) == (EVERY_VERSION, frozenset())


@pytest.mark.parametrize(
    ("platforms", "systems"),
    [
        ("win_amd64", {WINDOWS}),
        ("macosx_11_0_arm64", {MACOS}),
        ("manylinux2014_x86_64.manylinux_2_17_x86_64", {LINUX}),
        ("musllinux_1_2_aarch64", {LINUX}),
        ("win32.macosx_11_0_arm64", {WINDOWS, MACOS}),
        ("any", set()),
        # Python calls itself "linux" on Android before version 3.13.
        ("android_24_x86_64", set()),
        ("win32.freebsd_14_amd64", set()),
    ],
)
def test_systems(platforms: str, systems: set[System]) -> None:
    """A single system that slimify doesn't know makes all of them unknown."""
    assert find_target(f"demo-1.0-cp313-cp313-{platforms}.whl", "").systems == systems


class TestWhatTheNameSays:
    """Only a name that says where a wheel runs is a reason to slim it unasked."""

    @pytest.mark.parametrize(
        ("tags", "names_version"),
        [
            pytest.param("cp313-cp313-win32", True, id="one version"),
            pytest.param("cp311-abi3-win32", True, id="stable ABI"),
            pytest.param("py311-none-any", True, id="this and later"),
            pytest.param("py3-none-any", False, id="Python 3"),
            pytest.param("py2.py3-none-any", False, id="Python 2 and 3"),
            pytest.param("py313.py3-none-any", False, id="a version and Python 3"),
            pytest.param("graalpy242-x-any", False, id="another Python"),
        ],
    )
    def test_about_versions(self, tags: str, *, names_version: bool) -> None:
        """The metadata doesn't count, since almost every package has a lowest one."""
        target = find_target(f"demo-1.0-{tags}.whl", python(">=3.11"))
        assert target.names_version is names_version

    def test_about_no_version_or_system(self) -> None:
        """A file with another name says nothing, so nothing is claimed."""
        target = find_target("demo.whl", "")
        assert (target.names_version, target.any_system) == (False, False)


@pytest.mark.parametrize(
    ("tags", "names"),
    [
        pytest.param(
            "py3-none-any",
            ["Python 3.13", "Windows", "macOS", "Linux"],
            id="every version and system",
        ),
        pytest.param("cp313-cp313-win32", [], id="one of each"),
        pytest.param("cp313-none-any", ["Windows", "macOS", "Linux"], id="one version"),
        pytest.param("py3-none-win32", ["Python 3.13"], id="one system"),
        pytest.param(
            "cp313-none-win32.macosx_11_0_arm64", ["Windows", "macOS"], id="two systems"
        ),
        pytest.param("py314-none-win32", ["Python 3.14"], id="later versions only"),
        pytest.param("cp313-none-android_24_x86_64", [], id="an unknown system"),
    ],
)
def test_narrower_wheels(tags: str, names: list[str]) -> None:
    """A wheel can only be divided if it is for more than one version or system."""
    target = find_target(f"demo-1.0-{tags}.whl", "")
    assert [name for name, _ in narrow(target, (3, 13))] == names
