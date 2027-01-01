"""Tests for finding the releases of a package in an index."""

import base64
from collections.abc import Iterator
from pathlib import Path

import pytest

from slimify import _index
from slimify._index import PYPI, Download, Index, find_index_url
from slimify.dependencies import DependencyError
from tests.server import IndexServer, serve


@pytest.fixture
def server() -> Iterator[IndexServer]:
    """Run an index without packages."""
    with serve() as index:
        yield index


@pytest.fixture(autouse=True)
def _linux(monkeypatch: pytest.MonkeyPatch) -> None:
    """Choose the same wheels wherever the tests run."""
    monkeypatch.setattr(_index.sys, "platform", "linux")
    monkeypatch.setattr(_index.platform, "machine", lambda: "x86_64")


def find(server: IndexServer) -> list[Download]:
    """Return the releases of a package."""
    return Index(server.url).find_releases("demo")


class TestWhichReleases:
    """The line through the sizes follows what people get when they upgrade."""

    @pytest.mark.parametrize(
        ("versions", "expected"),
        [
            pytest.param(["1.0", "1.9", "1.10"], ["1.0", "1.9", "1.10"], id="all"),
            pytest.param(["1.0", "1.1rc1", "1.1"], ["1.0", "1.1"], id="no trials"),
            pytest.param(["0.1a1", "0.1a2"], ["0.1a1", "0.1a2"], id="only trials"),
            pytest.param(["1.0", "2.0", "1.0.1"], ["1.0", "2.0"], id="no late fixes"),
            pytest.param(["1.0", "1.0.post1"], ["1.0", "1.0.post1"], id="post release"),
            pytest.param(["2024.1", "1!1.0"], ["2024.1", "1!1.0"], id="epoch"),
            pytest.param(["old", "older"], ["old", "older"], id="not versions"),
        ],
    )
    def test_are_in_the_line(
        self, server: IndexServer, versions: list[str], expected: list[str]
    ) -> None:
        """A fix for an older series would make the line jump between two series."""
        for day, version in enumerate(versions, start=1):
            server.add(f"demo-{version}-py3-none-any.whl", date=f"2026-01-0{day}")
        # An index can list them in any order.
        server.files.reverse()
        assert [file.version for file in find(server)] == expected

    def test_are_sorted_by_version_without_dates(self, server: IndexServer) -> None:
        """Not every index tells when something was published."""
        for version in ("1.10", "1.9", "1.0"):
            server.add(f"demo-{version}-py3-none-any.whl")
        found = find(server)
        assert [file.version for file in found] == ["1.0", "1.9", "1.10"]
        assert {file.released for file in found} == {None}

    def test_are_sorted_by_version_if_a_date_is_missing(
        self, server: IndexServer
    ) -> None:
        """Nobody knows where that one would be in time."""
        server.add("demo-1.1-py3-none-any.whl")
        server.add("demo-1.0-py3-none-any.whl", date="2026-01-01")
        assert [file.version for file in find(server)] == ["1.0", "1.1"]

    def test_leave_out_what_was_taken_back(self, server: IndexServer) -> None:
        """Almost nobody gets a yanked release, or can use one without a wheel."""
        server.add("demo-1.0-py3-none-any.whl")
        server.add("demo-1.1-py3-none-any.whl", yanked="broken")
        server.add("demo-1.2.tar.gz")
        assert [file.version for file in find(server)] == ["1.0"]

    def test_have_the_date_of_their_first_wheel(self, server: IndexServer) -> None:
        """A wheel for a new Python can come much later."""
        server.add("demo-1.0-cp312-cp312-linux_x86_64.whl", date="2025-01-01")
        server.add("demo-1.0-cp313-cp313-linux_x86_64.whl", date="2026-01-01")
        [file] = find(server)
        assert "cp313" in file.wheel
        assert file.released is not None
        assert file.released.year == 2025


class TestWhichWheel:
    """One wheel stands for a release, chosen in the same way each time."""

    WHEELS = (
        "demo-1.0-cp313-cp313-manylinux_2_17_x86_64.manylinux2014_x86_64.whl",
        "demo-1.0-cp313-cp313t-manylinux_2_17_x86_64.whl",
        "demo-1.0-cp39-cp39-manylinux_2_17_x86_64.whl",
        "demo-1.0-pp311-pypy311_pp73-manylinux_2_17_x86_64.whl",
        "demo-1.0-cp314-cp314-musllinux_1_2_x86_64.whl",
        "demo-1.0-py2.py3-none-any.whl",
        "demo-1.0-odd-none-any.whl",
    )
    OTHERS = (
        "demo-1.0-cp314-cp314-manylinux_2_17_aarch64.whl",
        "demo-1.0-cp314-cp314-macosx_11_0_arm64.whl",
        "demo-1.0-cp314-cp314-win_amd64.whl",
    )

    def test_is_the_one_that_most_people_get(
        self, server: IndexServer, subtests: pytest.Subtests
    ) -> None:
        """Without the best one, it is the next in this list."""
        for wheel in (*self.OTHERS, *self.WHEELS):
            server.add(wheel)
        # The best ones of each: the newest Python, and then what fewer people use
        order = [self.WHEELS[n] for n in (0, 2, 1, 3, 4, 5, 6)]
        for wheel in order:
            with subtests.test(wheel):
                assert [file.wheel for file in find(server)] == [wheel]
            server.files = [f for f in server.files if f["filename"] != wheel]
        with (
            subtests.test("only for other systems"),
            pytest.raises(DependencyError, match="no release of demo has a wheel"),
        ):
            find(server)

    @pytest.mark.parametrize(
        ("system", "machine", "expected"),
        [
            ("darwin", "arm64", OTHERS[1]),
            ("win32", "AMD64", OTHERS[2]),
            ("linux", "aarch64", OTHERS[0]),
        ],
    )
    def test_is_for_this_system(
        self,
        server: IndexServer,
        monkeypatch: pytest.MonkeyPatch,
        system: str,
        machine: str,
        expected: str,
    ) -> None:
        """Python has other names for some systems than a wheel has."""
        monkeypatch.setattr(_index.sys, "platform", system)
        monkeypatch.setattr(_index.platform, "machine", lambda: machine)
        for wheel in (*self.WHEELS, *self.OTHERS):
            server.add(wheel)
        assert [file.wheel for file in find(server)] == [expected]


class TestPassword:
    """It goes to the index, and to nobody else."""

    WHEEL = "demo-1.0-py3-none-any.whl"

    def test_signs_in_with_the_address(
        self, server: IndexServer, tmp_path: Path
    ) -> None:
        """Characters such as @ are written as %40 in an address."""
        server.add(self.WHEEL, b"content")
        index = Index(server.url.replace("//", "//ann:p%40ss@"))
        [file] = index.find_releases("demo")
        assert index.download(file, tmp_path).read_bytes() == b"content"
        login = base64.b64encode(b"ann:p@ss").decode()
        assert server.logins == [f"Basic {login}"] * 2
        assert "ann" not in index.url

    def test_is_not_sent_to_another_server(
        self, server: IndexServer, tmp_path: Path, subtests: pytest.Subtests
    ) -> None:
        """The files of an index are often somewhere else."""
        with serve() as other:
            other.add(self.WHEEL, b"content")
            root = other.url.removesuffix("/simple")
            server.add(self.WHEEL, url=f"{root}/files/{self.WHEEL}")
            index = Index(server.url.replace("//", "//ann:secret@"))
            [file] = index.find_releases("demo")
            with subtests.test("named by the index"):
                index.download(file, tmp_path)
                assert other.logins == [None]
            server.files.clear()
            server.add(self.WHEEL)
            server.redirect = root
            [file] = index.find_releases("demo")
            with subtests.test("after a redirect"):
                index.download(file, tmp_path)
                assert server.logins[-1] is not None
                assert other.logins == [None, None]


class TestProblems:
    """Each message says what to do, and never shows a password."""

    @pytest.mark.parametrize(
        ("status", "message"),
        [
            pytest.param(401, "asks for a password", id="no password"),
            pytest.param(403, "asks for a password", id="refused"),
            pytest.param(404, "no such page: http.*/simple/demo/", id="no package"),
            pytest.param(500, "gave an error: HTTP Error 500", id="broken"),
        ],
    )
    def test_answer_of_the_index(
        self, server: IndexServer, status: int, message: str
    ) -> None:
        """The index can be there, and still have no answer."""
        server.status = status
        with pytest.raises(DependencyError, match=message):
            find(server)

    def test_index_without_json(self, server: IndexServer) -> None:
        """An older index only has web pages, without dates."""
        server.content_type = "text/html"
        with pytest.raises(DependencyError, match="doesn't list its files as JSON"):
            find(server)

    def test_no_connection(self) -> None:
        """Nothing listens there."""
        with pytest.raises(DependencyError, match="can't be reached"):
            Index("http://127.0.0.1:9/simple").find_releases("demo")

    def test_file_of_this_computer(self, server: IndexServer, tmp_path: Path) -> None:
        """An index could make slimify read any file with such an address."""
        secret = tmp_path / "secret"
        secret.touch()
        server.add("demo-1.0-py3-none-any.whl", url=secret.as_uri())
        [file] = find(server)
        with pytest.raises(DependencyError, match="is not on a server"):
            Index(server.url).download(file, tmp_path)


class TestIndexOfPip:
    """Without a setting, slimify looks where pip looks."""

    @pytest.fixture(autouse=True)
    def config(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
        """Leave out how pip is set up on this computer."""
        path = tmp_path / "pip.conf"
        path.touch()
        monkeypatch.delenv("PIP_INDEX_URL", raising=False)
        monkeypatch.setenv("PIP_CONFIG_FILE", str(path))
        return path

    def test_is_pypi_by_default(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """The files of the system could have one, so leave those out too."""
        monkeypatch.setattr(_index, "run", lambda _: (0, "global.timeout='5'"))
        assert find_index_url() == PYPI

    def test_can_be_in_a_file_or_a_variable(
        self, config: Path, monkeypatch: pytest.MonkeyPatch, subtests: pytest.Subtests
    ) -> None:
        """The variable wins, as it does for pip."""
        text = "[global]\nindex-url = https://one.example.org/simple\n"
        config.write_text(text, encoding="utf-8")
        with subtests.test("file"):
            assert find_index_url() == "https://one.example.org/simple"
        monkeypatch.setenv("PIP_INDEX_URL", "https://two.example.org/simple")
        with subtests.test("variable"):
            assert find_index_url() == "https://two.example.org/simple"
