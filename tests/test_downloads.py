"""Tests for what slimify asks pip and package servers."""

import subprocess
import sys
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from slimify import _log, dependencies
from slimify.dependencies import (
    DependencyError,
    _ask_pip,
    _download_size,
    download_wheel,
    measure_dependencies,
)
from slimify.inspection import InvalidWheelError
from tests.demo import build_package


class TestAskingPip:
    """Pip chooses the packages, and changes nothing on the computer."""

    def test_installs_nothing(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, subtests: pytest.Subtests
    ) -> None:
        """Without one of these options, pip would change the computer of the user."""
        calls: list[tuple[str, ...]] = []

        def fake(*arguments: str, index_url: str | None) -> str:
            assert index_url == "https://example.org/simple"
            calls.append(arguments)
            path = arguments[3].removeprefix("--report=")
            assert not Path(path).is_relative_to(Path.cwd()), (
                "pip writes in the project"
            )
            Path(path).write_text('{"install": [], "x": "\u00e9"}', encoding="utf-8")
            return ""

        monkeypatch.setattr(dependencies, "_run_pip", fake)
        wheel = tmp_path / "app-1.0-py3-none-any.whl"
        index_url = "https://example.org/simple"
        assert _ask_pip(wheel, [], index_url) == {"install": [], "x": "\u00e9"}
        _ask_pip(wheel, ["one", "two"], index_url)
        options = ("install", "--dry-run", "--ignore-installed")
        assert [call[:3] for call in calls] == [options, options], "pip would install"
        with subtests.test("wheel with and without extras"):
            assert [call[4:] for call in calls] == [
                (f"app @ {wheel.as_uri()}",),
                (f"app[one,two] @ {wheel.as_uri()}",),
            ]

    def test_uses_uv_without_pip(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """It can run pip for the Python that slimify runs on."""
        calls: list[list[str]] = []

        def fake(command: list[str], **_: object) -> subprocess.CompletedProcess[bytes]:
            calls.append(command)
            build_package(tmp_path, "other", 10)
            return subprocess.CompletedProcess(command, 0, b"")

        monkeypatch.setattr(dependencies.importlib.util, "find_spec", lambda _: None)
        monkeypatch.setattr(dependencies.shutil, "which", {"uv": "/bin/uv"}.get)
        monkeypatch.setattr(_log.subprocess, "run", fake)
        assert download_wheel("other", tmp_path).name == "other-1.0-py3-none-any.whl"
        uv = ["/bin/uv", "tool", "run", "--python", sys.executable, "pip"]
        options = ["--only-binary=:all:", "--disable-pip-version-check"]
        options += ["--no-color", "--quiet"]
        rest = ["--no-deps", f"--dest={tmp_path}", "other"]
        assert calls == [[*uv, "download", *options, *rest]]

    def test_needs_a_tool(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Without pip and uv, the message says what to install."""
        monkeypatch.setattr(dependencies.importlib.util, "find_spec", lambda _: None)
        monkeypatch.setattr(dependencies.shutil, "which", lambda _: None)
        with pytest.raises(DependencyError, match="install one of them"):
            measure_dependencies(build_package(tmp_path, "app", 10))

    @pytest.mark.usefixtures("index")
    def test_repeats_what_pip_says(self, tmp_path: Path) -> None:
        """Pip knows best why it can't find a package."""
        app = build_package(tmp_path, "app", 10, ["missing"])
        with pytest.raises(DependencyError, match=r"(?s)pip can.t find .*missing"):
            measure_dependencies(app)

    @pytest.mark.usefixtures("index")
    def test_refuses_an_unknown_extra(self, tmp_path: Path) -> None:
        """Pip only gives a warning, which nobody would see."""
        plain = build_package(tmp_path, "plain", 10)
        with pytest.raises(DependencyError, match="no extra called 'nope'"):
            measure_dependencies(plain, ["nope"])

    def test_refuses_a_file_that_is_not_a_wheel(self, tmp_path: Path) -> None:
        """The error is the same as for every other command."""
        broken = tmp_path / "broken-1.0-py3-none-any.whl"
        broken.write_bytes(b"")
        with pytest.raises(InvalidWheelError):
            measure_dependencies(broken)


class TestDownloadingAWheel:
    """A package can be looked up by name."""

    @pytest.mark.parametrize("name", ["other", "other==1.0", "Other >=1,<2"])
    def test_takes_names_and_versions(
        self, tmp_path: Path, index: Path, name: str
    ) -> None:
        """These look the same as in the requirements of a project."""
        build_package(index, "other", 10)
        assert download_wheel(name, tmp_path).name == "other-1.0-py3-none-any.whl"

    def test_says_when_there_is_no_such_version(
        self, tmp_path: Path, index: Path
    ) -> None:
        """The package exists, but not in this version."""
        build_package(index, "other", 10)
        with pytest.raises(DependencyError, match="pip can't find"):
            download_wheel("other==2", tmp_path)

    @pytest.mark.parametrize(
        "text",
        [
            pytest.param("--help", id="option"),
            pytest.param("-r x", id="file with requirements"),
            pytest.param("./other", id="folder"),
            pytest.param("https://x.y/z.whl", id="address"),
            pytest.param("a @ file:///b", id="name with an address"),
            pytest.param("", id="nothing"),
        ],
    )
    def test_refuses_other_things_that_pip_takes(
        self, tmp_path: Path, text: str
    ) -> None:
        """Pip would run code from some of these."""
        with pytest.raises(DependencyError, match="not the name of a package"):
            download_wheel(text, tmp_path)


@pytest.fixture
def server() -> Iterator[str]:
    """Serve one file, which is only asked for its size."""

    class Handler(BaseHTTPRequestHandler):
        def do_HEAD(self) -> None:
            found = self.path.startswith("/a.whl")
            self.send_response(200 if found else 404)
            self.send_header("Content-Length", "1234")
            if self.path.endswith("?sign-in"):
                self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()

        def log_request(self, code: object = "-", size: object = "-") -> None:
            """Stay quiet."""

    with HTTPServer(("127.0.0.1", 0), Handler) as http:
        threading.Thread(target=http.serve_forever, daemon=True).start()
        yield f"http://127.0.0.1:{http.server_port}"
        http.shutdown()


class TestDownloadSize:
    """Servers tell how large a file is, so it isn't downloaded."""

    def test_is_known_only_for_a_file(
        self, server: str, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The file is not downloaded, and a page is not mistaken for the file."""
        monkeypatch.setenv("no_proxy", "127.0.0.1")
        assert _download_size(f"{server}/a.whl") == 1234
        assert _download_size(f"{server}/b.whl") is None, "the server answers with 404"
        assert _download_size(f"{server}/a.whl?sign-in") is None, "this is a web page"

    def test_does_not_wait_forever(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """A server that never answers doesn't tell the size."""

        def fake(_: object, timeout: float | None = None) -> None:
            assert timeout == 60
            raise TimeoutError

        monkeypatch.setattr(dependencies.urllib.request, "urlopen", fake)
        assert _download_size("https://example.org/a.whl") is None
