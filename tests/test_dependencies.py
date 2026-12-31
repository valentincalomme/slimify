"""Tests for measuring what gets installed along with a wheel."""

from pathlib import Path

import pytest

from slimify.dependencies import (
    DependencyError,
    install_dependencies,
    measure_dependencies,
)
from tests.demo import build_package


class TestMeasuring:
    """The report shows which dependencies are worth their size."""

    @pytest.mark.usefixtures("index")
    def test_wheel_without_dependencies(self, tmp_path: Path) -> None:
        """The wheel itself is not one of them."""
        result = measure_dependencies(build_package(tmp_path, "app", 10))
        assert (result.packages, result.direct, result.size) == ((), (), 0)
        assert result.environment.startswith("Python 3.")

    def test_what_goes_without_each_dependency(
        self, tmp_path: Path, index: Path, subtests: pytest.Subtests
    ) -> None:
        """What another one needs too would stay, also when they go in circles."""
        sizes = {
            path.stem.split("-")[0]: path.stat().st_size
            for path in (
                build_package(index, "a", 1000, ["shared", "only_a", "app"]),
                build_package(index, "only_a", 2000, ["a"]),
                build_package(index, "b", 3000, ["Shared>=1", "c"]),
                build_package(index, "shared", 4000),
                build_package(index, "c", 5000),
            )
        }
        app = build_package(tmp_path, "app", 10, ["a", "b", "c"])
        result = measure_dependencies(app)

        with subtests.test("size of each package"):
            assert {p.name: p.size for p in result.packages} == sizes
        with subtests.test("size of all packages"):
            assert result.size == sum(sizes.values())
        with subtests.test("what needs them"):
            assert {p.name: p.needed_by for p in result.packages} == {
                "a": ("app", "only_a"),
                "b": ("app",),
                "c": ("app", "b"),
                "only_a": ("a",),
                "shared": ("a", "b"),
            }

        a, b, c = result.direct
        with subtests.test("a brings in one that nothing else needs"):
            assert a.package.name == "a"
            assert a.total == sizes["a"] + sizes["only_a"] + sizes["shared"]
            assert (a.freed, a.freed_packages) == (sizes["a"] + sizes["only_a"], 2)
        with subtests.test("b shares everything it needs"):
            assert b.package.name == "b"
            assert b.total == sizes["b"] + sizes["shared"] + sizes["c"]
            assert (b.freed, b.freed_packages) == (sizes["b"], 1)
        with subtests.test("c would stay, because b needs it"):
            assert c.package.name == "c"
            assert c.total == sizes["c"]
            assert (c.freed, c.freed_packages) == (0, 0)

    def test_equal_savings_are_sorted_by_what_they_bring_in(
        self, tmp_path: Path, index: Path
    ) -> None:
        """If removing them frees nothing, the largest total is worth a look first."""
        build_package(index, "a", 10, ["b"])
        build_package(index, "b", 10, ["a", "c"])
        build_package(index, "c", 10)
        app = build_package(tmp_path, "app", 10, ["c", "b", "a"])
        direct = measure_dependencies(app).direct
        assert [d.freed for d in direct] == [0, 0, 0], "the example has other savings"
        assert [d.package.name for d in direct] == ["a", "b", "c"]
        assert direct[0].total == direct[1].total > direct[2].total

    def test_extras_count_when_asked_for(
        self, tmp_path: Path, index: Path, subtests: pytest.Subtests
    ) -> None:
        """Requirements for another system or version of Python never do."""
        build_package(index, "web", 10, ["fast; extra == 'speed'", "slow"])
        for name in ("fast", "slow", "tool"):
            build_package(index, name, 10)
        requires = [
            "web[speed]",
            "tool; extra == 'dev'",
            "absent; python_version < '3'",
            "absent; sys_platform == 'nowhere'",
        ]
        app = build_package(tmp_path, "app", 10, requires)
        with subtests.test("extra of a dependency"):
            result = measure_dependencies(app)
            assert {p.name for p in result.packages} == {"web", "fast", "slow"}
            [web] = result.direct
            assert web.freed == result.size
        with subtests.test("extra of the wheel itself"):
            result = measure_dependencies(app, ["dev"])
            assert {d.package.name for d in result.direct} == {"web", "tool"}


class TestWhatCounts:
    """Maintainers choose which dependencies count for their limit."""

    @pytest.fixture
    def app(self, tmp_path: Path, index: Path) -> Path:
        """Build a wheel with two dependencies that share one, and one more."""
        build_package(index, "Big_One", 10, ["huge", "shared"])
        # It needs the app itself, but that doesn't bring in everything else
        build_package(index, "other", 10, ["shared", "app"])
        build_package(index, "huge", 10)
        build_package(index, "shared", 10)
        return build_package(tmp_path, "app", 10, ["Big_One", "other"])

    @pytest.mark.parametrize(
        ("include", "exclude", "counted"),
        [
            pytest.param(
                (), (), {"Big_One", "other", "huge", "shared"}, id="everything"
            ),
            pytest.param((), ("big.one",), {"other", "shared"}, id="without one"),
            pytest.param(
                (), ("huge", "shared"), {"Big_One", "other"}, id="without two"
            ),
            pytest.param(
                ("big-one",), (), {"Big_One", "huge", "shared"}, id="only one"
            ),
            pytest.param(
                ("other",), (), {"other", "shared"}, id="only one in a circle"
            ),
            pytest.param(
                ("big-one",), ("huge",), {"Big_One", "shared"}, id="only a part of one"
            ),
            pytest.param(("nothing",), (), set(), id="only an unknown one"),
        ],
    )
    def test_brings_along_what_only_it_needs(
        self,
        app: Path,
        include: tuple[str, ...],
        exclude: tuple[str, ...],
        counted: set[str],
        subtests: pytest.Subtests,
    ) -> None:
        """A name can be written in every way that pip accepts."""
        result = measure_dependencies(app, (), include, exclude)
        with subtests.test("names"):
            assert {package.name for package in result.counted} == counted
        with subtests.test("size"):
            assert result.counted_size == sum(p.size for p in result.counted)
        with subtests.test("the others are still listed"):
            assert len(result.packages) == 4

    def test_finds_names_that_do_not_occur(self, app: Path) -> None:
        """A typo would otherwise go unnoticed."""
        assert measure_dependencies(app).missing(["big-one", "typo"]) == ["typo"]


class TestInstalling:
    """Comparing two wheels needs what they import."""

    def test_leaves_out_the_wheel_itself(self, tmp_path: Path, index: Path) -> None:
        """Python would find a file there that is missing in the smaller wheel."""
        build_package(index, "direct", 10, ["indirect"])
        build_package(index, "indirect", 10)
        app = build_package(tmp_path, "app", 10, ["direct"])
        install_dependencies(app, tmp_path / "needed")
        found = {path.name for path in (tmp_path / "needed").glob("*.py")}
        assert found == {"direct.py", "indirect.py"}

    @pytest.mark.usefixtures("index")
    def test_error_of_pip_has_no_colours(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The action asks for colours, and slimify would show the codes of pip."""
        monkeypatch.setenv("FORCE_COLOR", "1")
        app = build_package(tmp_path, "app", 10, ["absent"])
        with pytest.raises(DependencyError, match="No matching distribution") as error:
            install_dependencies(app, tmp_path / "needed")
        assert "\x1b" not in str(error.value)

    @pytest.mark.usefixtures("index")
    def test_installs_nothing_without_dependencies(self, tmp_path: Path) -> None:
        """Then there is nothing to ask pip for."""
        install_dependencies(build_package(tmp_path, "app", 10), tmp_path / "needed")
        assert not (tmp_path / "needed").exists()
