"""Tests for removing code that can never run where the wheel is installed."""

from textwrap import dedent

import pytest

from slimify._target import ANYWHERE, Target, find_target
from tests.source.helpers import slim

PYTHON_313 = find_target("demo-1.0-cp313-cp313-any.whl", "")
FROM_311 = find_target("demo-1.0-py311-none-any.whl", "")
WINDOWS = find_target("demo-1.0-py3-none-win_amd64.whl", "")
UNIX = find_target("demo-1.0-py3-none-macosx_11_0_arm64.manylinux_2_28_x86_64.whl", "")
KINDS = ("other-versions", "other-systems", "type-checking")


def branches(source: str) -> str:
    """Slim code for Python 3.13."""
    source = dedent(source)
    new = slim(f"import sys\n{source}", code=("other-versions",), target=PYTHON_313)
    return new.removeprefix("import sys\n")


class TestBranches:
    """What is left stays on its line, and is still valid."""

    @pytest.mark.parametrize(
        ("before", "after"),
        [
            pytest.param(
                """\
                if sys.version_info < (3, 12):
                    x = 1
                y = 2
                """,
                """\


                y = 2
                """,
                id="never",
            ),
            pytest.param(
                """\
                if sys.version_info < (3, 12):
                    x = 1
                else:
                    x = 2
                """,
                """\


                if 1:
                    x = 2
                """,
                id="never, with else",
            ),
            pytest.param(
                """\
                if sys.version_info >= (3, 12):
                    x = 1
                else:  # old
                    x = 2
                """,
                """\
                if sys.version_info >= (3, 12):
                    x = 1


                """,
                id="always",
            ),
            pytest.param(
                """\
                if sys.version_info < (3, 11):
                    x = 1
                elif sys.version_info < (3, 12):
                    x = 2
                elif y:
                    x = 3
                else:
                    x = 4
                """,
                """\




                if y:
                    x = 3
                else:
                    x = 4
                """,
                id="the first ones never",
            ),
            pytest.param(
                """\
                if sys.version_info < (3, 11):
                    x = 1
                elif sys.version_info < (3, 12):
                    x = 2
                y = 1
                """,
                """\




                y = 1
                """,
                id="none of them ever",
            ),
            pytest.param(
                """\
                if y:
                    x = 1
                elif sys.version_info < (3, 12):
                    x = 2
                elif z:
                    x = 3
                """,
                """\
                if y:
                    x = 1


                elif z:
                    x = 3
                """,
                id="never, in the middle",
            ),
            pytest.param(
                """\
                if y:
                    x = 1
                elif sys.version_info < (3, 12):
                    x = 2
                else:
                    x = 3
                """,
                """\
                if y:
                    x = 1


                else:
                    x = 3
                """,
                id="never, before else",
            ),
            pytest.param(
                """\
                if y:
                    x = 1
                elif sys.version_info < (3, 12):
                    x = 2
                """,
                """\
                if y:
                    x = 1


                """,
                id="never, at the end",
            ),
            pytest.param(
                """\
                if y:
                    x = 1
                elif sys.version_info >= (3, 12):
                    x = 2
                elif z:
                    x = 3
                """,
                """\
                if y:
                    x = 1
                elif sys.version_info >= (3, 12):
                    x = 2


                """,
                id="always, in the middle",
            ),
            pytest.param(
                """\
                def f():
                    if sys.version_info < (3, 12):
                        return 1
                """,
                """\
                def f():
                    pass

                """,
                id="nothing else in the function",
            ),
            pytest.param(
                """\
                if y:
                    x = 1
                else:
                    if sys.version_info < (3, 12): x = 2
                    else: x = 3
                """,
                """\
                if y:
                    x = 1
                else:

                    if 1: x = 3
                """,
                id="inside else, on one line",
            ),
        ],
    )
    def test_that_are_left(self, before: str, after: str) -> None:
        """A branch that always runs is not moved to the left, to change little."""
        assert branches(before) == dedent(after)

    @pytest.mark.parametrize(
        "dead",
        [
            pytest.param("yield 1", id="makes the function a generator"),
            pytest.param("global x", id="changes what a name means"),
            pytest.param("x = 1  # slimify: keep", id="kept by a comment"),
            pytest.param("# Copyright 2026 Ada\n        x = 1", id="under a licence"),
        ],
    )
    def test_that_have_to_stay(self, dead: str) -> None:
        """Some code matters although it never runs."""
        source = f"def f():\n    if sys.version_info < (3, 12):\n        {dead}\n"
        assert branches(source) == source
        source = (
            "def f():\n    if sys.version_info >= (3, 12):\n        y\n"
            f"    else:\n        {dead}\n"
        )
        assert branches(source) == source


HEADER = """\
import os, platform, sys as system, typing
import sys
from sys import version_info
from typing_extensions import TYPE_CHECKING
"""


class TestConditions:
    """Only a condition that is the same everywhere says that code never runs."""

    @pytest.mark.parametrize(
        ("condition", "target"),
        [
            ("sys.version_info < (3, 11)", FROM_311),
            ("sys.version_info <= (3, 10, 9)", FROM_311),
            ("version_info[0] == 2", FROM_311),
            ("system.version_info[:2] == (3, 10)", FROM_311),
            ("sys.version_info[:2] in ((3, 9), (3, 10))", FROM_311),
            ("sys.version_info.major != 3", FROM_311),
            ("sys.version_info.minor > 13", PYTHON_313),
            ("not sys.version_info >= (3, 11)", FROM_311),
            ("sys.version_info > (3,) and sys.version_info < (3, 9)", FROM_311),
            ("sys.version_info < (3, 9) and unknown()", FROM_311),
            ("sys.version_info < (3, 9) or sys.version_info < (3, 10)", FROM_311),
            ("sys.platform == 'linux'", WINDOWS),
            ("sys.platform not in ('win32', 'cygwin')", WINDOWS),
            ("os.name == 'nt'", UNIX),
            ("sys.platform.startswith('win')", UNIX),
            ("platform.system() == 'Windows'", UNIX),
            ("TYPE_CHECKING", ANYWHERE),
            ("typing.TYPE_CHECKING", ANYWHERE),
        ],
    )
    def test_that_never_hold(self, condition: str, target: Target) -> None:
        """The code goes, whatever way the condition is written."""
        source = f"{HEADER}if {condition}:\n    x = 1\n"
        assert slim(source, code=KINDS, target=target) == f"{HEADER}\n\n"

    @pytest.mark.parametrize(
        ("condition", "target"),
        [
            pytest.param("sys.version_info < (3, 12)", FROM_311, id="some versions"),
            pytest.param("sys.version_info < (3, 13, 1)", PYTHON_313, id="a patch"),
            pytest.param("sys.version_info == (3, 13, 1)", PYTHON_313, id="exact"),
            pytest.param("sys.version_info[3] == 'x'", PYTHON_313, id="alpha or not"),
            pytest.param("sys.version_info < '3'", PYTHON_313, id="nonsense"),
            pytest.param("sys.version_info < oldest", PYTHON_313, id="a name"),
            pytest.param("sys.version_info is None", PYTHON_313, id="another operator"),
            pytest.param("f() and version_info < (3,)", PYTHON_313, id="calls first"),
            pytest.param("sys.platform == 'darwin'", UNIX, id="one of two systems"),
            pytest.param("sys.platform == 'linux'", ANYWHERE, id="every system"),
            pytest.param("platform.machine() == 'x'", UNIX, id="the processor"),
            pytest.param("f(x)() == 1", UNIX, id="any call"),
            pytest.param("(a or b).name == 'nt'", UNIX, id="any attribute"),
            pytest.param("x.y.z", UNIX, id="any name"),
            pytest.param("not x", UNIX, id="the opposite of any name"),
        ],
    )
    def test_that_may_hold(self, condition: str, target: Target) -> None:
        """In doubt, the code stays."""
        source = f"{HEADER}if {condition}:\n    x = 1\n"
        assert slim(source, code=KINDS, target=target) == source

    @pytest.mark.parametrize(
        "other",
        [
            "def f(sys): ...",
            "sys = 1",
            "import fake as sys",
            "from .compat import sys",
            "class sys: ...",
            "def sys(): ...",
            "async def sys(): ...",
            "try: ...\nexcept E as sys: ...",
            "match x:\n    case [*sys]: ...",
            "match x:\n    case 1 as sys: ...",
            "match x:\n    case {**sys}: ...",
        ],
    )
    def test_on_a_name_with_two_meanings(self, other: str) -> None:
        """Then it is not certain that this is the module of Python."""
        source = f"import sys\n{other}\nif sys.version_info < (3,):\n    x = 1\n"
        assert slim(source, code=KINDS, target=PYTHON_313) == source

    def test_on_a_constant_for_type_checkers(self) -> None:
        """Type checkers also know this name when it is not imported."""
        source = "TYPE_CHECKING = False\nif TYPE_CHECKING:\n    import x\n"
        assert slim(source, code=KINDS) == "TYPE_CHECKING = False\n\n\n"

    @pytest.mark.parametrize("kind", KINDS)
    def test_of_one_kind_only(self, kind: str) -> None:
        """Each kind can be chosen without the others."""
        target = find_target("demo-1.0-cp313-cp313-win32.whl", "")
        tests = {
            "other-versions": "sys.version_info < (3, 12)",
            "other-systems": "os.name == 'posix'",
            "type-checking": "TYPE_CHECKING",
        }
        for name, condition in tests.items():
            source = f"{HEADER}if {condition}:\n    x = 1\n"
            changed = slim(source, code=(kind,), target=target) != source
            assert changed == (name == kind), name
