"""Tests for finding what a package can't do without."""

import subprocess
import sys
from collections.abc import Collection
from pathlib import Path, PurePosixPath
from textwrap import dedent

import pytest

from slimify import diagnosis as diagnosis_module
from slimify._source import CannotSlimError
from slimify.diagnosis import DiagnosisError, Need, Problem, _Trial, diagnose_wheel
from slimify.inspection import open_wheel
from slimify.settings import Override, Settings
from slimify.slimming import COMMENTS
from slimify.verification import verify_wheel
from tests.demo import build_wheel, read_wheel

PYTHON = subprocess.list2cmdline([sys.executable]) + " -P"
ALL = Settings(comments=("all",), docstrings=("all",))
MANY = "\n".join(f'def f{n}():\n    """Text {n}."""\n' for n in range(20))


def found(needs: tuple[Need, ...]) -> list[tuple[str, int | None, str]]:
    """Return what is needed, without the reason."""
    return [(n.item.path, n.item.line, n.item.name) for n in needs]


def test_nothing_is_needed(tmp_path: Path) -> None:
    """Then the result is the same as slimming."""
    wheel = build_wheel(tmp_path, {"greetings/broken.py": "import not_installed"})
    diagnosis = diagnose_wheel(wheel, None, ALL)
    assert diagnosis.tried
    assert diagnosis.not_importable == ("greetings.broken",)
    assert diagnosis.needs == ()
    assert diagnosis.size_without_needs == diagnosis.report.new_size
    assert diagnosis.report.savings > 0


def test_nothing_to_try(tmp_path: Path) -> None:
    """Nothing is run when nothing can be removed."""
    wheel = build_wheel(tmp_path, {"greetings/a.py": "raise SystemExit"})
    diagnosis = diagnose_wheel(wheel, None, Settings(keep=("*",)), "exit 1")
    assert diagnosis.tried == ()
    assert diagnosis.report.savings == 0


def test_only_tries_what_the_overrides_ask_for(tmp_path: Path) -> None:
    """A protected module has nothing to try, and its docstrings are not needed."""
    reader = "from greetings.many import f3\nWORDS = f3.__doc__.split()\n"
    files = {"greetings/many.py": MANY, "greetings/reader.py": reader}
    wheel = build_wheel(tmp_path, files)
    override = Override(files=("greetings/many.py",), docstrings=())
    settings = Settings(docstrings=("all",), overrides=(override,))
    diagnosis = diagnose_wheel(wheel, None, settings)
    assert diagnosis.needs == ()
    tried = {item.path for item in diagnosis.tried if item.line is not None}
    assert "greetings/core.py" in tried
    assert "greetings/many.py" not in tried


def test_finds_each_docstring_and_why(tmp_path: Path) -> None:
    """Only what is needed stays, and the report says which line needs it."""
    reader = dedent("""\
        from greetings.many import f3, f17
        from greetings.many import f18

        def first_word(function):
            return function.__doc__.split()[0]

        WORDS = [first_word(f3), first_word(f17)]
        NUMBER = int((f18.__doc__ or "Text x.").split()[1].strip("."))
        """)
    wheel = build_wheel(
        tmp_path, {"greetings/many.py": MANY, "greetings/reader.py": reader}
    )
    seen: list[Need] = []
    diagnosis = diagnose_wheel(wheel, tmp_path / "out", ALL, on_need=seen.append)

    assert tuple(seen) == diagnosis.needs
    assert found(diagnosis.needs) == [
        ("greetings/many.py", 11, "f3"),
        ("greetings/many.py", 53, "f17"),
        ("greetings/many.py", 56, "f18"),
    ]
    one, two, three = (need.problem for need in diagnosis.needs)
    assert one == two
    assert (one.module, one.path, one.line) == (
        "greetings.reader",
        "greetings/reader.py",
        5,
    )
    assert one.code == "return function.__doc__.split()[0]"
    assert one.message.startswith("AttributeError: 'NoneType'")
    assert three.line == 8
    assert three.message.startswith("ValueError")

    assert diagnosis.report.output is not None
    assert verify_wheel(wheel, diagnosis.report.output).differences == ()
    assert diagnosis.size_without_needs < diagnosis.report.new_size
    assert diagnosis.report.new_size < diagnosis.report.size


def test_finds_files_and_comments(tmp_path: Path) -> None:
    """Files that are opened by a computed name, and comments that are read."""
    reader = dedent("""\
        import inspect
        from pathlib import Path

        import greetings.many

        # The sum of the parts is hidden from slimify.
        path = Path(__file__).parent / "tests" / ("na" + "mes" + ".c" + "sv")
        path.read_text(encoding="utf-8")
        assert "# marker" in inspect.getsource(greetings.many)
        """)
    wheel = build_wheel(
        tmp_path,
        {"greetings/many.py": f"{MANY}# marker\n", "greetings/reader.py": reader},
    )
    diagnosis = diagnose_wheel(wheel, tmp_path / "out", ALL)
    assert diagnosis.report.output is not None
    files = read_wheel(diagnosis.report.output)
    assert "greetings/tests/names.csv" in files
    assert "greetings/tests/test_core.py" not in files
    assert found(diagnosis.needs) == [
        ("greetings/tests/names.csv", None, ""),
        ("greetings/many.py", COMMENTS, ""),
    ]


def test_needs_that_hide_each_other(tmp_path: Path) -> None:
    """One of these two is enough, so only one has to stay."""
    reader = "from greetings.many import f3, f9\nassert f3.__doc__ or f9.__doc__"
    wheel = build_wheel(
        tmp_path, {"greetings/many.py": MANY, "greetings/reader.py": reader}
    )
    diagnosis = diagnose_wheel(wheel, None, ALL)
    assert found(diagnosis.needs) == [("greetings/many.py", 29, "f9")]


def test_only_what_the_settings_ask(tmp_path: Path) -> None:
    """A docstring that would stay anyway is not tried."""
    source = '"""Do.\n\nArgs:\n    a: b\n"""\ndef f():\n    """Do."""'
    wheel = build_wheel(
        tmp_path,
        {
            "greetings/a.py": source,
            "greetings/b.py": (
                "import greetings.a\nassert 'Args' in greetings.a.__doc__"
            ),
        },
    )
    settings = Settings(docstrings=("sections",), keep=("*/tests/*",))
    diagnosis = diagnose_wheel(wheel, None, settings)
    assert found(diagnosis.needs) == [("greetings/a.py", 1, "the module")]
    assert {item.line for item in diagnosis.tried} >= {1}
    assert COMMENTS not in {item.line for item in diagnosis.tried}


def test_lines_of_a_module(tmp_path: Path) -> None:
    """A line that isn't there is empty, for example in a file that was made later."""
    wheel = build_wheel(tmp_path, {"greetings/a.py": b"  one\n  \xff\n  three"})
    with open_wheel(wheel, ALL) as contents:
        trial = _Trial(tmp_path, contents, ALL)
    lines = [trial.line("greetings/a.py", number) for number in range(5)]
    assert lines == ["", "one", "\ufffd", "three", ""]
    assert trial.line("other.py", 1) == ""


def test_command_uses_modules_that_never_change(tmp_path: Path) -> None:
    """All modules are broken for a moment, and work again after that."""
    files = {"greetings/plain.py": "x = 1\n", "greetings/many.py": MANY}
    wheel = build_wheel(tmp_path, files)
    code = "import greetings.plain, greetings.many as m; m.f7.__doc__[0]"
    diagnosis = diagnose_wheel(wheel, None, ALL, f'{PYTHON} -c "{code}"')
    assert found(diagnosis.needs) == [("greetings/many.py", 23, "f7")]


def test_lost_name_has_no_line(tmp_path: Path) -> None:
    """Nothing fails, so there is no place to point to."""
    source = 'def f():\n    """Do."""\n    return 1\nif f.__doc__:\n    y = 1\n'
    wheel = build_wheel(tmp_path, {"greetings/a.py": source})
    diagnosis = diagnose_wheel(wheel, None, ALL)
    [need] = diagnosis.needs
    assert need.problem == Problem("lost y", "greetings.a")


def test_code_that_can_not_be_parsed_is_not_tried(tmp_path: Path) -> None:
    """Slimming leaves it alone too."""
    wheel = build_wheel(tmp_path, {"greetings/old.py": "print 'hello'  # note"})
    diagnosis = diagnose_wheel(wheel, None, ALL)
    assert "greetings/old.py" not in {item.path for item in diagnosis.tried}


def test_module_that_can_not_lose_only_a_part(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Then it stays as it was, like slimming does."""
    real = diagnosis_module.slim_module

    def fake(
        source: bytes, settings: Settings, path: PurePosixPath, needed: Collection[int]
    ) -> bytes:
        if needed and path.name == "many.py":
            raise CannotSlimError
        return real(source, settings, path, needed)

    wheel = build_wheel(
        tmp_path,
        {"greetings/many.py": f"{MANY}if not f0.__doc__:\n    raise ValueError\n"},
    )
    settings = Settings(docstrings=("all",), keep=("*/tests/*",))
    with open_wheel(wheel, settings) as contents:
        site = tmp_path / "site"
        contents.archive.extractall(site)
        trial = _Trial(site, contents, settings)
        monkeypatch.setattr(diagnosis_module, "slim_module", fake)
        path = site / "greetings" / "many.py"
        before = path.read_bytes()
        items = [item for item in trial.items if item.path == "greetings/many.py"]
        trial.remove(items)
        assert path.read_bytes() != before
        trial.remove(items[1:])
        assert path.read_bytes() == before


def test_command(tmp_path: Path) -> None:
    """What only shows in use is found by running a command."""
    wheel = build_wheel(tmp_path, {"greetings/many.py": MANY})
    script = tmp_path / "script.py"
    script.write_text(
        "from greetings.many import f7\n"
        "import sys\n"
        "if not f7.__doc__:\n"
        "    print('FAILED test_f7')\n"
        "    sys.exit('1 failed')\n"
    )
    diagnosis = diagnose_wheel(wheel, None, ALL, f'{PYTHON} "{script}"')
    assert found(diagnosis.needs) == [("greetings/many.py", 23, "f7")]
    problem = diagnosis.needs[0].problem
    assert (problem.message, problem.module, problem.path) == (
        "FAILED test_f7",
        None,
        None,
    )


@pytest.mark.parametrize(
    ("command", "message"),
    [
        (f'{PYTHON} -c "raise SystemExit(3)"', "fails with .* too: exit code 3"),
        (
            f"{PYTHON} -c \"import os; os.write(1, b'one\\ntwo \\xff\\n'); 1 / 0\"",
            "too: ZeroDivisionError: division by zero",
        ),
        (
            f"{PYTHON} -c \"print('x'); print('ERROR a'); print('y'); exit(1)\"",
            "too: ERROR a$",
        ),
        (f'{PYTHON} -c "pass"', "doesn't use the wheel"),
    ],
)
def test_command_that_says_nothing(tmp_path: Path, command: str, message: str) -> None:
    """A command that can't tell a good wheel from a bad one is refused."""
    with pytest.raises(DiagnosisError, match=message):
        diagnose_wheel(build_wheel(tmp_path), None, ALL, command)


def test_nothing_can_be_imported(tmp_path: Path) -> None:
    """Without imports or a command there is nothing to go by."""
    files = dict.fromkeys(
        ["greetings/__init__.py", "greetings/a.py"], '"""Doc."""\nimport not_installed'
    )
    with pytest.raises(DiagnosisError, match="are the dependencies installed"):
        diagnose_wheel(build_wheel(tmp_path, files), None, ALL)
