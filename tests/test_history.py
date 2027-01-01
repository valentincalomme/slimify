"""Tests for measuring the releases of a package."""

from collections.abc import Iterator
from pathlib import Path

import pytest

from slimify._progress import listen
from slimify.dependencies import DependencyError
from slimify.history import measure_history
from slimify.settings import Settings
from slimify.slimming import slim_wheel
from tests.demo import build_wheel
from tests.server import IndexServer, serve


@pytest.fixture
def server() -> Iterator[IndexServer]:
    """Run an index without packages."""
    with serve() as index:
        yield index


@pytest.fixture
def settings(server: IndexServer) -> Settings:
    """Look in that index."""
    return Settings(index_url=server.url)


class TestSizes:
    """Each release is measured as if someone downloaded and slimmed it."""

    def test_are_those_of_the_wheels(
        self, server: IndexServer, settings: Settings, tmp_path: Path
    ) -> None:
        """They are the same as with `slimify slim`."""
        old = build_wheel(tmp_path)
        new = build_wheel(tmp_path, {"greetings/more.py": "x = 1  # one\n"}, "1.1")
        server.add_all({old: "2026-01-02", new: "2026-03-04"})
        history = measure_history("greetings", settings)
        assert [
            (r.version, f"{r.released:%d-%m-%Y}", r.wheel, r.size, r.new_size)
            for r in history.releases
        ] == [
            (version, date, wheel.name, report.size, report.new_size)
            for version, date, wheel in (
                ("1.0", "02-01-2026", old),
                ("1.1", "04-03-2026", new),
            )
            for report in [slim_wheel(wheel)]
        ]
        assert history.total == 2
        assert history.releases[0].savings_percent > 10

    def test_depend_on_the_settings(
        self, server: IndexServer, settings: Settings, tmp_path: Path
    ) -> None:
        """The line can show what more slimming would bring."""
        server.add_all({build_wheel(tmp_path): "2026-01-02"})
        more = Settings(index_url=server.url, comments=("all",))
        [one], [other] = (
            measure_history("greetings", s).releases for s in (settings, more)
        )
        assert other.size == one.size
        assert other.new_size < one.new_size

    def test_progress_counts_releases(
        self, server: IndexServer, settings: Settings, tmp_path: Path
    ) -> None:
        """It would jump back and forth if it counted the files of each wheel too."""
        wheels = [build_wheel(tmp_path, version=v) for v in ("1.0", "1.1")]
        server.add_all(dict.fromkeys(wheels, "2026-01-02"))
        steps: list[tuple[str, int, int]] = []
        with listen(lambda *step: steps.append(step)):
            measure_history("greetings", settings)
        assert steps == [
            ("Looking up the releases of greetings", 0, 0),
            ("Measuring releases", 0, 2),
            ("Measuring releases", 1, 2),
        ]


class TestManyReleases:
    """Some packages have thousands."""

    @pytest.mark.parametrize(
        ("limit", "expected"),
        [
            pytest.param(1, [9], id="only the newest"),
            pytest.param(2, [0, 9], id="both ends"),
            pytest.param(4, [0, 3, 6, 9], id="spread evenly"),
            pytest.param(10, list(range(10)), id="all"),
        ],
    )
    def test_are_spread(
        self,
        server: IndexServer,
        settings: Settings,
        tmp_path: Path,
        limit: int,
        expected: list[int],
    ) -> None:
        """The newest is always there, because that is what people get now."""
        content = build_wheel(tmp_path).read_bytes()
        for n in range(10):
            server.add(f"greetings-1.{n}-py3-none-any.whl", content, f"2026-01-1{n}")
        history = measure_history("greetings", settings, limit=limit)
        assert [r.version for r in history.releases] == [f"1.{n}" for n in expected]
        assert history.total == 10


class TestProblems:
    """One bad release doesn't hide the others."""

    def test_broken_wheel_is_skipped(
        self, server: IndexServer, settings: Settings, tmp_path: Path
    ) -> None:
        """The report names it, because the line says nothing about it."""
        server.add_all({build_wheel(tmp_path): "2026-01-02"})
        server.add("greetings-1.1-py3-none-any.whl", b"broken", "2026-01-03")
        history = measure_history("greetings", settings)
        assert [r.version for r in history.releases] == ["1.0"]
        [skipped] = history.skipped
        assert skipped.version == "1.1"
        assert skipped.reason.startswith("not a readable wheel")

    def test_only_broken_wheels(self, server: IndexServer, settings: Settings) -> None:
        """Then there is nothing to show."""
        server.add("greetings-1.0-py3-none-any.whl", b"broken")
        with pytest.raises(DependencyError, match=r"1\.0: not a readable wheel"):
            measure_history("greetings", settings)

    def test_not_a_name(self) -> None:
        """A version makes no sense here, and a path would be another page."""
        for text in ("rich==15.0.0", "../rich", ""):
            with pytest.raises(DependencyError, match="is not the name of a package"):
                measure_history(text)

    def test_pattern_without_files(self, server: IndexServer, tmp_path: Path) -> None:
        """It counts as a mistake only if it matches nothing in every release."""
        old = build_wheel(tmp_path)
        new = build_wheel(tmp_path, {"greetings/more.py": ""}, "1.1")
        server.add_all({old: "2026-01-02", new: "2026-03-04"})
        keep = ("greetings/more.py", "greetings/mroe.py")
        settings = Settings(index_url=server.url, keep=keep)
        unmatched = measure_history("greetings", settings).unmatched
        assert [pattern.pattern for pattern in unmatched] == ["greetings/mroe.py"]
