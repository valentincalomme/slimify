"""A package index on this computer, for what slimify asks an index without pip."""

import json
import threading
from collections.abc import Generator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

JSON = "application/vnd.pypi.simple.v1+json"


@dataclass
class IndexServer:
    """What the index has, which a test can change while it runs."""

    url: str = ""
    """The address for `index-url`."""
    files: list[dict[str, object]] = field(default_factory=list)
    """What the page of every package lists."""
    contents: dict[str, bytes] = field(default_factory=dict)
    content_type: str = JSON
    status: int = 200
    redirect: str | None = None
    """Where the files are, if they are on another server."""
    logins: list[str | None] = field(default_factory=list)
    """How each request signed in."""

    def add(
        self, wheel: str, content: bytes = b"", date: str | None = None, **more: object
    ) -> None:
        """Publish a wheel at noon of this day."""
        file = {"filename": wheel, "url": f"../../files/{wheel}", **more}
        if date is not None:
            file["upload-time"] = f"{date}T12:00:00.5Z"
        self.files.append(file)
        self.contents[f"/files/{wheel}"] = content

    def add_all(self, wheels: Mapping[Path, str]) -> None:
        """Publish these files, each on its day."""
        for path, date in wheels.items():
            self.add(path.name, path.read_bytes(), date)


@contextmanager
def serve() -> Generator[IndexServer]:
    """Run an index without packages."""
    index = IndexServer()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            index.logins.append(self.headers["Authorization"])
            content = index.contents.get(self.path, b"")
            if self.path.startswith("/simple/"):
                content = json.dumps({"files": index.files}).encode()
            elif index.redirect is not None:
                self.send_response(302)
                self.send_header("Location", f"{index.redirect}{self.path}")
                self.end_headers()
                return
            self.send_response(index.status)
            self.send_header("Content-Type", index.content_type)
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        def log_request(self, code: object = "-", size: object = "-") -> None:
            """Stay quiet."""

    with (
        pytest.MonkeyPatch.context() as patch,
        ThreadingHTTPServer(("127.0.0.1", 0), Handler) as http,
    ):
        patch.setenv("no_proxy", "127.0.0.1")
        index.url = f"http://127.0.0.1:{http.server_port}/simple"
        threading.Thread(target=http.serve_forever, daemon=True).start()
        try:
            yield index
        finally:
            http.shutdown()
