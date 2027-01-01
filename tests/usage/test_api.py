"""Examples for the page about Python."""

from pathlib import Path

import pytest

from tests.usage.files import prepare, serve_releases


@pytest.fixture(autouse=True)
def _project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    prepare(tmp_path)
    monkeypatch.chdir(tmp_path)


@pytest.fixture
def _index(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Let pip find the packages of the examples, instead of those on PyPI."""
    monkeypatch.setenv("PIP_NO_INDEX", "1")
    monkeypatch.setenv("PIP_FIND_LINKS", str(tmp_path / "packages"))


def test_slim() -> None:
    """Write a smaller wheel."""
    # --8<-- [start:slim]
    from slimify.settings import Settings
    from slimify.slimming import slim_wheel

    settings = Settings(comments=("all",), docstrings=("sections",))
    report = slim_wheel("dist/greetings-1.0-py3-none-any.whl", "slimmed", settings)

    print(f"{report.savings_percent:.0f}% smaller")
    for file in report.removed:
        print(file.path, file.category)
    # --8<-- [end:slim]
    assert report.savings_percent > 10
    assert Path("slimmed/greetings-1.0-py3-none-any.whl").exists()


def test_inspect() -> None:
    """List unnecessary files."""
    # --8<-- [start:inspect]
    from slimify.inspection import inspect_wheel

    report = inspect_wheel("dist/greetings-1.0-py3-none-any.whl")
    tests = [file.path for file in report.flagged if file.category == "tests"]
    # --8<-- [end:inspect]
    assert len(tests) == 3


def test_makeup() -> None:
    """See what takes the space."""
    # --8<-- [start:makeup]
    from slimify.makeup import measure_wheel

    makeup = measure_wheel("dist/greetings-1.0-py3-none-any.whl")
    for part in makeup.parts:
        print(part.kind, f"{part.size / makeup.size:.0%}")
    # --8<-- [end:makeup]
    assert sum(part.size for part in makeup.parts) == makeup.size


def test_comments() -> None:
    """Find what slimming left behind."""
    # --8<-- [start:comments]
    from slimify.comments import find_comments
    from slimify.settings import Settings

    settings = Settings(forbid_comments=("all",))
    report = find_comments("dist/greetings-1.0-py3-none-any.whl", settings)
    for comment in report.comments:
        print(comment.path, comment.line, comment.text)
    # --8<-- [end:comments]
    assert len(report.comments) == 4


@pytest.mark.usefixtures("_index")
def test_dependencies() -> None:
    """Find out what else gets downloaded."""
    # --8<-- [start:dependencies]
    from slimify.dependencies import measure_dependencies

    dependencies = measure_dependencies("shop/shop-1.0-py3-none-any.whl")
    for direct in dependencies.direct:
        print(direct.package.name, direct.total, direct.freed)
    # --8<-- [end:dependencies]
    assert len(dependencies.packages) == 5


def test_compare() -> None:
    """Find out what grew."""
    # --8<-- [start:compare]
    from slimify.comparison import compare_wheels

    comparison = compare_wheels(
        "dist/greetings-1.0-py3-none-any.whl", "next/greetings-1.1-py3-none-any.whl"
    )
    print(f"{comparison.growth_percent:+.1f}%")
    for file in comparison.files:
        print(file.path, file.growth)
    # --8<-- [end:compare]
    assert comparison.growth > 0


def test_history(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Chart every release."""
    with serve_releases(tmp_path / "releases") as url:
        monkeypatch.setenv("PIP_INDEX_URL", url)
        # --8<-- [start:history]
        from pathlib import Path

        from slimify.chart import draw_history
        from slimify.history import measure_history

        history = measure_history("greetings")
        for release in history.releases:
            print(release.version, release.released, release.size, release.new_size)
        Path("size.svg").write_text(draw_history(history), encoding="utf-8")
        # --8<-- [end:history]
    assert len(history.releases) == 3
    assert Path("size.svg").exists()


def test_verify() -> None:
    """Compare two wheels."""
    # --8<-- [start:verify]
    from slimify.slimming import slim_wheel
    from slimify.verification import verify_wheel

    wheel = "dist/greetings-1.0-py3-none-any.whl"
    report = slim_wheel(wheel, "slimmed")
    assert report.output is not None
    result = verify_wheel(wheel, report.output)
    assert not result.differences
    # --8<-- [end:verify]


@pytest.mark.usefixtures("_index")
def test_install() -> None:
    """Get a wheel from an index, and compare it with what it needs next to it."""
    # --8<-- [start:install]
    from pathlib import Path

    from slimify.dependencies import download_wheel, install_dependencies
    from slimify.slimming import slim_wheel
    from slimify.verification import verify_wheel

    wheel = download_wheel("payments", Path("downloads"))
    install_dependencies(wheel, Path("needed"))
    report = slim_wheel(wheel, "slimmed")
    assert report.output is not None
    result = verify_wheel(wheel, report.output, dependencies="needed")
    # --8<-- [end:install]
    assert result.passed


def test_badge() -> None:
    """Show how much smaller the wheel became."""
    # --8<-- [start:badge]
    from slimify.badge import badge_json, badge_markdown
    from slimify.slimming import slim_wheel

    report = slim_wheel("dist/greetings-1.0-py3-none-any.whl")
    print(badge_markdown(report.size, report.new_size))
    print(badge_json(report.size, report.new_size))  # For shields.io
    # --8<-- [end:badge]
    assert report.new_size < report.size


def test_diagnose() -> None:
    """Find what the package needs."""
    # --8<-- [start:diagnose]
    from slimify.diagnosis import diagnose_wheel
    from slimify.settings import Settings

    settings = Settings(docstrings=("all",))
    diagnosis = diagnose_wheel(
        "shell/greetings-1.0-py3-none-any.whl", "slimmed", settings
    )
    for need in diagnosis.needs:
        print(need.item.path, need.item.name, need.problem.message)
    # --8<-- [end:diagnose]
    assert [need.item.name for need in diagnosis.needs] == ["greet"]


def test_logging() -> None:
    """Show what slimify does."""
    # --8<-- [start:logging]
    import logging

    logging.basicConfig()
    logging.getLogger("slimify").setLevel(logging.DEBUG)
    # --8<-- [end:logging]
    assert logging.getLogger("slimify.slimming").isEnabledFor(logging.DEBUG)
    logging.getLogger("slimify").setLevel(logging.NOTSET)


def test_load_settings() -> None:
    """Read the settings of the project."""
    # --8<-- [start:settings]
    from slimify.settings import load_settings

    settings = load_settings({"comments": "directives,todos"})
    # --8<-- [end:settings]
    assert settings.comments == ("directives", "todos")
