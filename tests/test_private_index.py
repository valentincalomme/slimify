"""Tests for looking up packages in an index that asks for a password."""

import base64
import subprocess
import threading
from collections.abc import Iterator
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import Mock

import pytest

from slimify import _log
from slimify.cli import main
from slimify.dependencies import DependencyError, _pinned, measure_dependencies
from tests.demo import build_package

USER, PASSWORD = "ann", "s3cret-word"


@dataclass
class Index:
    """A package index that only answers with the right name and password."""

    packages: Path
    port: int = 0
    refused: list[str] = field(default_factory=list)
    """The requests that came without the password."""

    def url(self, login: str = "") -> str:
        """Return the address for pip, with a login such as `ann:password@`."""
        return f"http://{login}127.0.0.1:{self.port}/simple"

    @property
    def secret_url(self) -> str:
        """The address with everything that is needed to use it."""
        return self.url(f"{USER}:{PASSWORD}@")

    def read(self, path: str) -> tuple[str, bytes] | None:
        """Return the type and content of a page or file, if there is one."""
        kind, name = path.strip("/").split("/")
        if kind == "files":
            return "application/octet-stream", (self.packages / name).read_bytes()
        links = [
            f'<a href="/files/{file.name}">{file.name}</a>'
            for file in self.packages.glob(f"{name}-*.whl")
        ]
        return ("text/html", "".join(links).encode()) if links else None


@pytest.fixture
def index(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Index]:
    """Run a private index with two packages, where `first` needs `second`."""
    index = Index(tmp_path / "packages")
    build_package(index.packages, "first", 1000, ["second"])
    build_package(index.packages, "second", 2000)
    login = base64.b64encode(f"{USER}:{PASSWORD}".encode()).decode()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            allowed = self.headers["Authorization"] == f"Basic {login}"
            found = index.read(self.path) if allowed else None
            if not allowed:
                index.refused.append(f"{self.command} {self.path}")
            kind, content = found or ("text/plain", b"")
            self.send_response(200 if found else 404 if allowed else 401)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(content)))
            if not allowed:
                self.send_header("WWW-Authenticate", 'Basic realm="packages"')
            self.end_headers()
            if self.command == "GET":
                self.wfile.write(content)

        # The base class chose this name too.
        do_HEAD = do_GET  # ruff: ignore[mixed-case-variable-in-class-scope]

        # The base class chose the name.
        # ruff: ignore[builtin-parameter-shadowing]
        def log_message(self, format: str, *args: object) -> None:
            """Stay quiet."""

    # Nothing on this computer may change what pip and slimify do.
    for name in ("PIP_NO_INDEX", "PIP_FIND_LINKS", "PIP_INDEX_URL", "PIP_NO_INPUT"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("PIP_CONFIG_FILE", str(tmp_path / "none"))
    monkeypatch.setenv("NETRC", str(tmp_path / "netrc"))
    (tmp_path / "netrc").touch()
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    monkeypatch.chdir(tmp_path)
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as http:
        index.port = http.server_port
        threading.Thread(target=http.serve_forever, daemon=True).start()
        yield index
        http.shutdown()


@pytest.fixture
def app(tmp_path: Path) -> str:
    """Return a wheel that needs a package from the private index."""
    return str(build_package(tmp_path, "app", 10, ["first"]))


class TestWhereThePasswordComesFrom:
    """The address is a setting of slimify. The password can stay out of it."""

    def test_pip_is_already_set_up(
        self, index: Index, app: str, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Without settings for slimify, those of pip are used."""
        monkeypatch.setenv("PIP_INDEX_URL", index.secret_url)
        self.check_sizes(index, app, None)

    def test_in_the_address(self, index: Index, app: str) -> None:
        """This is what CI does, with a secret in an environment variable."""
        self.check_sizes(index, app, index.secret_url)

    def test_in_a_netrc_file(self, index: Index, app: str, tmp_path: Path) -> None:
        """The address has no password, so it can be in a file that is committed."""
        login = f"machine 127.0.0.1 login {USER} password {PASSWORD}"
        (tmp_path / "netrc").write_text(login, encoding="utf-8")
        self.check_sizes(index, app, index.url())

    def check_sizes(self, index: Index, app: str, index_url: str | None) -> None:
        """Compare the sizes with those of the files in the index."""
        sizes = {
            file.name.split("-")[0]: file.stat().st_size
            for file in index.packages.iterdir()
        }
        result = measure_dependencies(app, index_url=index_url)
        assert {package.name: package.size for package in result.packages} == sizes
        # Otherwise this only tests an index that is open to everyone.
        assert any(request.startswith("HEAD") for request in index.refused), (
            "the index told the size of a file without asking for a password"
        )


class TestCommands:
    """Every command that looks up packages uses the setting."""

    @pytest.fixture(autouse=True)
    def _settings(self, index: Index, monkeypatch: pytest.MonkeyPatch) -> None:
        # The setting has to win over what pip is set up for.
        monkeypatch.setenv("PIP_INDEX_URL", "http://127.0.0.1:9/simple")
        monkeypatch.setenv("SLIMIFY_INDEX_URL", index.secret_url)

    def test_inspect_dependencies(
        self, app: str, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """The total holds packages from the private index."""
        assert main(["inspect", app, "--dependencies"]) == 0, capsys.readouterr().err
        assert "With 2 dependencies" in capsys.readouterr().out

    def test_inspect_package(self, capsys: pytest.CaptureFixture[str]) -> None:
        """A private package can be downloaded by name."""
        code = main(["inspect", "--package", "second"])
        assert code == 0, capsys.readouterr().err
        assert "second-1.0-py3-none-any.whl" in capsys.readouterr().out

    def test_check_total(self, app: str, capsys: pytest.CaptureFixture[str]) -> None:
        """The limit on the total counts packages from the private index."""
        code = main(["check", app, "--max-total-size", "1MB"])
        assert code == 0, capsys.readouterr().err
        assert "with dependencies): ok" in capsys.readouterr().out


class TestPasswordStaysSecret:
    """Output of slimify often ends up in the public log of a CI run."""

    def test_wrong_password(self, index: Index, app: str) -> None:
        """The message says that the login is wrong, without showing it."""
        with pytest.raises(DependencyError, match="401") as error:
            measure_dependencies(app, index_url=index.url(f"{USER}:wr0ng-word@"))
        assert "wr0ng-word" not in str(error.value), "the message shows the password"

    def test_missing_package(self, index: Index, tmp_path: Path) -> None:
        """The message names the package, but not the address with the password."""
        app = build_package(tmp_path, "app", 10, ["missing"])
        with pytest.raises(DependencyError, match="missing") as error:
            measure_dependencies(app, index_url=index.secret_url)
        assert PASSWORD not in str(error.value), "the message shows the password"

    def test_not_in_the_arguments_of_pip(
        self, index: Index, app: str, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Every user of a computer can list the arguments of running programs."""
        run = Mock(wraps=subprocess.run)
        monkeypatch.setattr(_log.subprocess, "run", run)
        measure_dependencies(app, index_url=index.secret_url)
        commands = [" ".join(call.args[0]) for call in run.call_args_list]
        assert len(commands) == 2, "one to choose packages, one to measure them"
        assert not [command for command in commands if PASSWORD in command]

    def test_not_in_the_log(
        self, index: Index, app: str, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """It shows where pip looked, and hides how it got in."""
        options = ["--dependencies", "--index-url", index.secret_url, "--verbose"]
        assert main(["inspect", app, *options]) == 0
        log = capsys.readouterr().err
        assert f"--index-url is '{index.url('****@')}'" in log
        assert PASSWORD not in log, "the log shows the password"


class TestPinned:
    """The size has to be that of the file that pip chose, and not of a newer one."""

    def test_from_an_index(self) -> None:
        """The version is enough."""
        item = {"metadata": {"name": "first", "version": "1.0"}}
        assert _pinned(item) == "first==1.0"

    def test_from_an_address(self) -> None:
        """An index doesn't have to know a package that comes from elsewhere."""
        item = {
            "metadata": {"name": "first", "version": "1.0"},
            "download_info": {"url": "https://example.org/first-1.0.whl"},
            "is_direct": True,
        }
        assert _pinned(item) == "first @ https://example.org/first-1.0.whl"
