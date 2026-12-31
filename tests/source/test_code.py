"""Tests for removing asserts, debug logs and type hints."""

import pytest

from tests.source.helpers import slim


class TestAsserts:
    """They go as with `python -O`, but only where nothing else can change."""

    @pytest.mark.parametrize(
        ("before", "after"),
        [
            pytest.param("x\nassert x\ny\n", "x\n\ny\n", id="own line"),
            pytest.param("x\nassert x, 'why'  # note\n", "x\n\n", id="with a comment"),
            pytest.param("assert (\n    x\n)\ny\n", "\n\n\ny\n", id="several lines"),
            pytest.param("assert x; y\n", "pass; y\n", id="before another"),
            pytest.param("y; assert x\n", "y; pass\n", id="behind another"),
            pytest.param("assert x;\r\ny\r\n", "\r\ny\r\n", id="Windows"),
            pytest.param("if x: assert y\n", "if x: pass\n", id="behind a colon"),
            pytest.param(
                "if x: assert (y,\n  z); y\n",
                "if x: pass \\\n; y\n",
                id="several lines, before another",
            ),
            pytest.param(
                "def f():\n    assert x\n    assert y\n",
                "def f():\n    pass\n\n",
                id="only asserts",
            ),
            pytest.param(
                "def f():\n    assert x\n    'text'\n",
                "def f():\n    pass\n    'text'\n",
                id="before a string, which must not become the docstring",
            ),
            pytest.param(
                "try:\n    x\nexcept E:\n    assert x\nfinally:\n    assert y\n",
                "try:\n    x\nexcept E:\n    pass\nfinally:\n    pass\n",
                id="in try",
            ),
            pytest.param(
                "match x:\n    case 1:\n        assert x\n",
                "match x:\n    case 1:\n        pass\n",
                id="in match",
            ),
            pytest.param(
                "é = 'é'; assert é\n", "é = 'é'; pass\n", id="wide characters"
            ),
        ],
    )
    def test_go(self, before: str, after: str) -> None:
        """The lines below keep their number."""
        assert slim(before, code=("asserts",)) == after

    @pytest.mark.parametrize(
        "source",
        [
            pytest.param("assert (y := x)\n", id="gives a name a value"),
            pytest.param("def f():\n    assert (yield)\n", id="yields"),
            pytest.param("async def f():\n    assert await x\n", id="awaits"),
            pytest.param("assert x  # slimify: keep\n", id="kept by a comment"),
            pytest.param("# slimify: skip-file\nassert x\n", id="skipped file"),
        ],
    )
    def test_stay_if_they_do_more(self, source: str) -> None:
        """The rest of the program needs what these do."""
        assert slim(source, code=("asserts",)) == source

    @pytest.mark.parametrize(
        "path", ["demo/testing/tools.py", "demo/testing.py", "demo/test_x.py"]
    )
    def test_stay_in_code_for_tests(self, path: str) -> None:
        """A test without its asserts would always pass."""
        assert slim("assert x\n", code=("asserts",), path=path) == "assert x\n"


class TestDebugLogs:
    """Only calls that can't do anything else go."""

    @pytest.mark.parametrize(
        "call",
        [
            "logger.debug('text')",
            "logging.debug('%s', x, exc_info=True)",
            "self._log.debug(f'{x!r}')",
            "_LOGGER.debug('%d', len(x))",
            "http_logger.debug(', '.join(x))",
        ],
    )
    def test_go(self, call: str) -> None:
        """Loggers are known by their name."""
        assert slim(f"x\n{call}\n", code=("debug-logs",)) == "x\n\n"

    @pytest.mark.parametrize(
        "call",
        [
            pytest.param("logger.info('text')", id="another level"),
            pytest.param("app.debug('text')", id="another object"),
            pytest.param("debug('text')", id="another function"),
            pytest.param("get()().debug('text')", id="unknown object"),
            pytest.param("logger.debug(queue.pop())", id="calls something"),
            pytest.param("logger.debug(count())", id="calls a function"),
            pytest.param("logger.debug(f()())", id="calls what it calls"),
            pytest.param("logger.debug(x := 1)", id="gives a name a value"),
            pytest.param("x = logger.debug('text')", id="uses the result"),
        ],
    )
    def test_stay(self, call: str) -> None:
        """A message may be the only place where something happens."""
        assert slim(f"{call}\n", code=("debug-logs",)) == f"{call}\n"


class TestLocalHints:
    """Python never looks at the hints of variables in a function."""

    @pytest.mark.parametrize(
        ("before", "after"),
        [
            pytest.param("x: int = 1", "x = 1", id="with a value"),
            pytest.param("x: 'a=b' = (y)", "x = (y)", id="with text"),
            pytest.param("(x): (int) = 1", "(x) = 1", id="in brackets"),
            pytest.param(
                "x: dict[\n        str, int\n    ] = {}",
                "x  \\\n \\\n= {}",
                id="several lines",
            ),
            pytest.param("self.x: int = 1", "self.x = 1", id="attribute"),
            pytest.param("self.x: int", "pass", id="attribute without a value"),
            pytest.param("x: int\n    x = 1", "\n    x = 1", id="value comes later"),
            pytest.param("x: int\n    x: int = 1", "\n    x = 1", id="hint again"),
        ],
    )
    def test_go(self, before: str, after: str) -> None:
        """The value stays where it is."""
        source = "def f(self):\n    {}\n"
        assert slim(source.format(before), code=("local-hints",)) == source.format(
            after
        ).replace("    \n", "\n")

    @pytest.mark.parametrize(
        "source",
        [
            pytest.param("x: int = 1\n", id="module"),
            pytest.param("class A:\n    x: int = 1\n", id="field of a class"),
            pytest.param(
                "def f():\n    class A:\n        x: int = 1\n", id="class in a function"
            ),
            pytest.param("def f():\n    x: int\n", id="says that the name is local"),
            pytest.param(
                "def f():\n    x: int\n    def g(): x = 1\n", id="other function"
            ),
            pytest.param("def f():\n    x[0]: int\n", id="looks something up"),
            pytest.param("def f():\n    x: (y := 1) = 1\n", id="names something"),
            pytest.param(
                "def f():\n    x: int = 1  # slimify: keep\n", id="kept by a comment"
            ),
        ],
    )
    def test_stay(self, source: str) -> None:
        """Dataclasses and Pydantic read those of a class."""
        assert slim(source, code=("local-hints",)) == source

    def test_go_for_a_parameter(self) -> None:
        """A parameter is a local name already."""
        source = (
            "def f(a, *b, c, **d):\n    a: int\n    b: int\n    c: int\n    d: int\n"
        )
        result = slim(source, code=("local-hints",))
        assert result == "def f(a, *b, c, **d):\n    pass\n\n\n\n"

    def test_leave_the_value_alone(self) -> None:
        """What the value does has nothing to do with the hint."""
        source = "def f():\n    x: int = yield 1\n"
        assert slim(source, code=("local-hints",)) == "def f():\n    x = yield 1\n"


class TestFunctionHints:
    """Programs can read these, so they are a kind of their own."""

    @pytest.mark.parametrize(
        ("before", "after"),
        [
            pytest.param("def f(a: int): x\n", "def f(a): x\n", id="parameter"),
            pytest.param("def f(a: int = 1): x\n", "def f(a = 1): x\n", id="default"),
            pytest.param(
                "def f(a:A, /, b:B, *c:C, d:D, **e:E): x\n",
                "def f(a, /, b, *c, d, **e): x\n",
                id="every kind of parameter",
            ),
            pytest.param("def f() -> int: x\n", "def f(): x\n", id="result"),
            pytest.param("def f() -> (int): x\n", "def f(): x\n", id="in brackets"),
            pytest.param("def f() -> 'A -> B': x\n", "def f(): x\n", id="text"),
            pytest.param(
                "def f(\n    a: dict[\n        str, int\n    ],\n): x\n",
                "def f(\n    a\n\n,\n): x\n",
                id="parameter on several lines",
            ),
            pytest.param(
                "def f() -> dict[\n    str, int\n]: x\n",
                "def f() \\\n \\\n: x\n",
                id="result on several lines",
            ),
            pytest.param("async def f(a: int): x\n", "async def f(a): x\n", id="async"),
            pytest.param(
                "class A:\n    x: int\n    @property\n    def f(self) -> int: x\n",
                "class A:\n    x: int\n    @property\n    def f(self): x\n",
                id="method",
            ),
            pytest.param(
                "@functools.wraps(g)\ndef f(a: int): x\n",
                "@functools.wraps(g)\ndef f(a): x\n",
                id="decorator that doesn't care",
            ),
        ],
    )
    def test_go(self, before: str, after: str) -> None:
        """Names and defaults stay."""
        assert slim(before, code=("function-hints",)) == after

    @pytest.mark.parametrize(
        "source",
        [
            pytest.param("@app.get('/')\ndef f(a: int): x\n", id="FastAPI"),
            pytest.param("@f.register\ndef _(a: int): x\n", id="singledispatch"),
            pytest.param("@x[0]\ndef f(a: int): x\n", id="unknown decorator"),
            pytest.param("def f(a: int): x  # slimify: keep\n", id="one line"),
            pytest.param(
                "def f(\n    a: int  # slimify: keep\n) -> int:\n    x\n",
                id="kept by a comment",
            ),
            pytest.param("def f(a: (y := 1)) -> (z := 2): x\n", id="names something"),
        ],
    )
    def test_stay(self, source: str) -> None:
        """Many decorators read the hints of the function."""
        assert slim(source, code=("function-hints",)) == source
