"""Tests that every message about something that is wrong is explained."""

import ast
import re
from collections.abc import Iterator

import pytest

from tests.usage.test_examples import DOCS, ROOT

# By convention, a text for the user gets one of these names before it is raised.
NAMES = {"msg", "message", "failure"}
FUNCTIONS = {"_warn", "_fail"}


def messages(source: str) -> Iterator[str]:
    """Yield the messages in a module, with `…` for each part that varies."""
    for node in ast.walk(ast.parse(source)):
        texts: list[ast.expr] = []
        match node:
            case ast.Assign(targets=[ast.Name(id=name)], value=text) if name in NAMES:
                texts = [text]
            case ast.Call(func=ast.Name(id=name), args=[text, *_]) if name in FUNCTIONS:
                texts = [text]
            # The hook for Hatchling
            case ast.Call(func=ast.Attribute(attr="_stop"), args=[_, text]):
                texts = [text]
            # Such a function returns what is wrong, or None.
            case ast.FunctionDef(returns=ast.expr() as hint) if (
                ast.unparse(hint) == "str | None"
            ):
                parts = [n for n in ast.walk(node) if isinstance(n, ast.Return)]
                texts = [part.value for part in parts if part.value]
            case _:
                pass
        for text in texts:
            written = _write(text)
            # Of the rest, such as `{origin}: {error}`, another line has the text.
            if any(map(str.isalpha, written)):
                yield written


def _write(text: ast.expr) -> str:
    match text:
        case ast.Constant(value=str(value)):
            return value
        case ast.JoinedStr(values=parts):
            written = "".join(
                part.value
                if isinstance(part, ast.Constant) and isinstance(part.value, str)
                else "…"
                for part in parts
            )
            # What is around it says where it went wrong, or what another program said.
            return written.strip("…:, \n")
        case _:
            return ""


def test_every_message_is_explained(subtests: pytest.Subtests) -> None:
    """Someone who searches the documentation for a message has to find it."""
    page = (DOCS / "reference" / "messages.md").read_text(encoding="utf-8")
    paths = sorted((ROOT / "src" / "slimify").glob("*.py"))
    found = {path.name: set(messages(path.read_text("utf-8"))) for path in paths}
    action = (ROOT / "action.yml").read_text(encoding="utf-8")
    found["action.yml"] = set(re.findall(r'::error::([^"]+)"', action))
    for name, texts in found.items():
        with subtests.test(name):
            missing = {text for text in texts if f"| `{text}` |" not in page}
            assert missing == set(), "explain these in docs/reference/messages.md"
    with subtests.test("messages that are gone"):
        shown = {
            row.split("`")[1] for row in page.splitlines() if row.startswith("| `")
        }
        assert shown == set().union(*found.values())
