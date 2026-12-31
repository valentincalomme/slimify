"""Tests for the settings that slimify suggests for a build backend.

`tests/usage/test_backends.py` builds a package with these settings.
"""

import re
import tomllib
from collections.abc import Iterable
from pathlib import PurePosixPath

import pytest
from hypothesis import given
from hypothesis import strategies as st

from slimify._advice import BACKENDS, BuildAdvice, advise
from slimify._rules import Category
from slimify.inspection import inspect_wheel
from tests.conftest import MakeWheel

CORE = "demo/core.py"
HATCHLING = "Wheel-Version: 1.0\nGenerator: hatchling 1.33.0\n"


def suggest(flagged: Iterable[str], others: Iterable[str] = (CORE,)) -> list[str]:
    """Return the patterns for a wheel from Hatchling, without what is before them."""
    advice = advise(
        HATCHLING,
        {PurePosixPath(path): Category.TESTS for path in flagged},
        [PurePosixPath(path) for path in others],
    )
    if advice.settings is None:
        return []
    settings = tomllib.loads(advice.settings)
    patterns = settings["tool"]["hatch"]["build"]["targets"]["wheel"]["exclude"]
    return [pattern.removeprefix("**/") for pattern in patterns]


class TestPatterns:
    """The settings are short, and only name what is unnecessary."""

    @pytest.mark.parametrize(
        ("flagged", "patterns"),
        [
            pytest.param(
                ["demo/tests/test_a.py", "demo/tests/data/b.csv"],
                ["demo/tests"],
                id="a directory with tests is named once",
            ),
            pytest.param(
                ["demo/tests/a.py", "demo/sub/tests/b.py"],
                ["demo/**/tests"],
                id="directories with the same name share a pattern",
            ),
            pytest.param(
                ["demo/Makefile", "demo/sub/Makefile"],
                ["demo/**/Makefile"],
                id="files with the same name share a pattern",
            ),
            pytest.param(
                ["demo/fast/a.c", "demo/fast/b.c"],
                ["demo/fast/a.c", "demo/fast/b.c"],
                id="a directory that can get other modules is not named",
            ),
        ],
    )
    def test_are_as_short_as_is_safe(
        self, flagged: list[str], patterns: list[str]
    ) -> None:
        """A long list is hard to maintain, and a pattern that is too wide hurts."""
        assert suggest(flagged) == patterns

    def test_spare_files_in_use(self, subtests: pytest.Subtests) -> None:
        """The package needs those, although they are in a directory with tests."""
        used = [CORE, "demo/tests/helpers.py"]
        with subtests.test("in the same directory"):
            assert suggest(["demo/tests/test_a.py"], used) == ["demo/tests/test_a.py"]
        with subtests.test("in a directory with the same name"):
            flagged = ["demo/a/tests/x.py", "demo/b/tests/y.py"]
            assert suggest(flagged, used) == ["demo/a/tests", "demo/b/tests"]


class TestUncertain:
    """Without certainty there are no settings, so the user is sent to the guide."""

    @pytest.mark.parametrize(
        ("flagged", "others"),
        [
            pytest.param(
                ["tests/test_a.py"],
                [CORE],
                id="a setting must have added what is next to the package",
            ),
            pytest.param(
                ["demo/what[1]?.bak"], [CORE], id="the name would be read as a pattern"
            ),
            pytest.param(
                ["demo/Makefile"],
                [CORE, "demo/vendor/demo/Makefile"],
                id="every pattern would match a file in use too",
            ),
        ],
    )
    def test_paths(self, flagged: list[str], others: list[str]) -> None:
        """A wrong setting would be worse than none."""
        assert suggest(flagged, others) == []

    @pytest.mark.parametrize(
        ("metadata", "generator"),
        [
            pytest.param("", None, id="not named"),
            pytest.param("Generator:\nTag: x", None, id="empty"),
            pytest.param(
                "Generator: setuptools (80.9.0)",
                "setuptools (80.9.0)",
                id="needs the place of the package",
            ),
        ],
    )
    def test_backends(self, metadata: str, generator: str | None) -> None:
        """The report still says what built the wheel, if that is known."""
        flagged = {PurePosixPath("demo/tests/a.py"): Category.TESTS}
        advice = advise(metadata, flagged, [PurePosixPath(CORE)])
        assert advice == BuildAdvice(generator, None)

    @pytest.mark.parametrize("name", BACKENDS)
    def test_never_leaves_sources_out_of_the_sdist(self, name: str) -> None:
        """Whoever installs from the sdist has to compile them."""
        flagged = {PurePosixPath("demo/fast.c"): Category.SOURCES}
        advice = advise(f"Generator: {name} 1.0", flagged, [PurePosixPath(CORE)])
        assert (advice.settings is not None) == (name in {"hatchling", "uv"})


class TestReport:
    """The report on a wheel has the advice."""

    WHEEL = "demo-1.0.dist-info/WHEEL"

    def test_has_settings_for_the_backend(self, make_wheel: MakeWheel) -> None:
        """The wheel itself says what built it."""
        files = {CORE: "", "demo/tests/test_a.py": "", self.WHEEL: HATCHLING}
        assert inspect_wheel(make_wheel(files)).advice == BuildAdvice(
            "hatchling 1.33.0",
            '[tool.hatch.build.targets.wheel]\nexclude = ["**/demo/tests"]',
        )

    def test_has_none_for_a_tidy_wheel(self, make_wheel: MakeWheel) -> None:
        """There is nothing to leave out."""
        files = {CORE: "", self.WHEEL: HATCHLING}
        assert inspect_wheel(make_wheel(files)).advice is None

    def test_has_no_settings_for_a_data_directory(self, make_wheel: MakeWheel) -> None:
        """The path in the wheel is not one in the project."""
        path = "demo-1.0.data/purelib/demo/tests/test_a.py"
        advice = inspect_wheel(
            make_wheel({CORE: "", path: "", self.WHEEL: HATCHLING})
        ).advice
        assert advice == BuildAdvice("hatchling 1.33.0", None)


PATHS = st.lists(
    st.sampled_from(["demo", "tests", "docs", "sub", "a.py"]), min_size=1, max_size=5
).map("/".join)


@given(flagged=st.sets(PATHS, min_size=1), others=st.sets(PATHS))
def test_patterns_match_the_flagged_files_and_no_others(
    flagged: set[str], others: set[str]
) -> None:
    """This holds at any depth, because the package can be in `src` or not."""
    others -= flagged
    patterns = suggest(flagged, others)
    if not patterns:
        return
    parts = "|".join(pattern.replace("/**/", "/(?:.+/)?") for pattern in patterns)
    matching = re.compile(rf"(?:.+/)?(?:{parts})(?:/.+)?")
    assert {path for path in flagged | others if matching.fullmatch(path)} == flagged
