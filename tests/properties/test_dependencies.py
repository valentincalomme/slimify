"""Rules for measuring what a wheel needs."""

from collections.abc import Collection, Iterable, Mapping
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pip._vendor.packaging.markers import Marker

from slimify import dependencies
from slimify.dependencies import _applies, measure_dependencies
from tests.demo import build_package
from tests.properties.helpers import same_directory

VERSIONS = st.sampled_from(["3", "3.9", "3.10", "3.11", "3.11.0", "3.13", "4.0"])
COMPARISONS = st.sampled_from(["<", "<=", "==", "!=", ">=", ">"])
VERSION_MARKERS = st.builds(
    "{} {} '{}'".format,
    st.sampled_from(["python_version", "python_full_version"]),
    COMPARISONS,
    VERSIONS,
) | st.builds("'{}' {} python_version".format, VERSIONS, COMPARISONS)
WORDS = st.sampled_from(["linux", "win32", "", "dev", "Dev_Tools"])
WORD_MARKERS = st.builds(
    "{} {} '{}'".format,
    st.sampled_from(["sys_platform", "extra"]),
    st.sampled_from(["==", "!="]),
    WORDS,
)
MARKERS = st.recursive(
    VERSION_MARKERS | WORD_MARKERS,
    lambda inner: st.one_of(
        st.builds("({}) and {}".format, inner, inner),
        st.builds("{} or ({})".format, inner, inner),
    ),
    max_leaves=5,
)
LETTERS = "abcdef"
GRAPHS = st.fixed_dictionaries(
    {name: st.sets(st.sampled_from(["app", *LETTERS])) for name in ["app", *LETTERS]}
)


def closure(graph: Mapping[str, Collection[str]], start: Iterable[str]) -> set[str]:
    """Return everything that these need, in the simplest way that works."""
    found = set(start)
    while more := {other for name in found for other in graph[name]} - found:
        found |= more
    return found


class TestDependencies:
    """Slimify has to agree with pip about what gets installed."""

    @given(
        MARKERS,
        st.sampled_from(["3.9.1", "3.11.0", "3.13.2", "4.0.0"]),
        st.sampled_from(["linux", "win32"]),
        st.sampled_from(["", "dev", "dev-tools"]),
    )
    def test_any_condition_means_the_same_as_for_pip(
        self, marker: str, version: str, platform: str, extra: str
    ) -> None:
        """Conditions are read without a library, so compare with the real one."""
        values = {
            "python_version": version.rpartition(".")[0],
            "python_full_version": version,
            "sys_platform": platform,
            "extra": extra,
        }
        assert _applies(marker, values) == Marker(marker).evaluate(values)

    @same_directory
    @given(GRAPHS, st.sets(st.sampled_from(LETTERS)))
    def test_any_dependencies_are_measured(
        self, tmp_path: Path, graph: dict[str, set[str]], excluded: set[str]
    ) -> None:
        """Totals and savings are right for any graph, also with circles in it."""
        present = closure(graph, ["app"])
        sizes = {name: 2**n for n, name in enumerate(LETTERS)}
        report = {
            "environment": {
                "python_version": "3.13",
                "platform_system": "Linux",
                "platform_machine": "x86_64",
            },
            "install": [
                {
                    "metadata": {
                        "name": name,
                        "version": "1",
                        "requires_dist": sorted(graph[name]),
                    },
                    "download_info": {"url": name},
                }
                for name in sorted(present)
            ],
        }
        wheel = build_package(tmp_path, "app", 1)
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(dependencies, "_ask_pip", lambda *_: report)
            patch.setattr(dependencies, "_download_size", sizes.__getitem__)
            result = measure_dependencies(wheel, exclude=tuple(excluded))

        others = present - {"app"}
        assert {package.name for package in result.packages} == others, (
            "other packages were measured than pip installs"
        )
        assert result.size == sum(sizes[name] for name in others)
        for package in result.packages:
            needed_by = {n for n in present if package.name in graph[n]} - {
                package.name
            }
            assert set(package.needed_by) == needed_by, (
                f"{package.name} is needed by others"
            )

        assert {d.package.name for d in result.direct} == graph["app"] - {"app"}
        alone = {**graph, "app": set()}
        for direct in result.direct:
            name = direct.package.name
            without = {**graph, "app": graph["app"] - {name}}
            freed = others - closure(without, ["app"])
            assert direct.freed == sum(sizes[n] for n in freed), (
                f"wrong savings without {name}"
            )
            assert direct.freed_packages == len(freed), (
                f"wrong number of packages without {name}"
            )
            assert direct.total == sum(
                sizes[n] for n in closure(alone, [name]) - {"app"}
            ), f"wrong total for {name}"

        left = {name: needs - excluded for name, needs in graph.items()}
        counted = {package.name for package in result.counted}
        assert counted == closure(left, ["app"]) - {"app"}, (
            "excluding packages left out the wrong ones"
        )
