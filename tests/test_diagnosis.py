"""Tests for finding what a package can't do without."""

import subprocess
import sys
from collections.abc import Collection
from pathlib import Path, PurePosixPath
from textwrap import dedent

import pytest

from slimify import diagnosis as diagnosis_module
from slimify._source import CannotSlimError
from slimify._target import Target
from slimify.diagnosis import DiagnosisError, Need, Problem, _Trial, diagnose_wheel
from slimify.inspection import open_wheel
from slimify.settings import Override, Settings
from slimify.slimming import CODE, COMMENTS
from slimify.verification import verify_wheel
from tests.demo import build_wheel, read_wheel, written

PYTHON = subprocess.list2cmdline([sys.executable]) + " -P"
ALL = Settings(comments=("all",), docstrings=("all",))
MANY = "\n".join(f'def f{n}():\n    """Text {n}."""\n' for n in range(20))


def found(needs: tuple[Need, ...]) -> list[tuple[str, int | None, str]]:
    """Return what is needed, without the reason."""
    return [(n.item.path, n.item.line, n.item.name) for n in needs]


class TestWhatIsTried:
    """Only what slimming would remove is tried, since the rest stays anyway."""

    def test_nothing_if_everything_stays(self, tmp_path: Path) -> None:
        """Nothing is run when nothing can be removed."""
        wheel = build_wheel(tmp_path, {"greetings/a.py": "raise SystemExit"})
        diagnosis = diagnose_wheel(wheel, None, Settings(keep=("*",)), "exit 1")
        assert diagnosis.tried == ()
        assert diagnosis.report.savings == 0

    def test_only_what_the_settings_ask_for(self, tmp_path: Path) -> None:
        """With `sections`, a docstring that has none is not tried."""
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
        lines = {item.line for item in diagnosis.tried}
        assert 1 in lines, "the docstring with a section was not tried"
        assert COMMENTS not in lines, "comments were tried, but they would stay"

    def test_only_what_the_overrides_ask_for(self, tmp_path: Path) -> None:
        """A protected module has nothing to try, and its docstrings are not needed."""
        reader = "from greetings.many import f3\nWORDS = f3.__doc__.split()\n"
        files = {"greetings/many.py": MANY, "greetings/reader.py": reader}
        wheel = build_wheel(tmp_path, files)
        override = Override(files=("greetings/many.py",), docstrings=())
        settings = Settings(docstrings=("all",), overrides=(override,))
        diagnosis = diagnose_wheel(wheel, None, settings)
        assert diagnosis.needs == ()
        tried = {item.path for item in diagnosis.tried if item.line is not None}
        assert "greetings/core.py" in tried, "the general settings are not used"
        assert "greetings/many.py" not in tried, "the override is not used"

    def test_no_code_that_can_not_be_parsed(self, tmp_path: Path) -> None:
        """Slimming leaves it alone too."""
        wheel = build_wheel(tmp_path, {"greetings/old.py": "print 'hello'  # note"})
        diagnosis = diagnose_wheel(wheel, None, ALL)
        assert "greetings/old.py" not in {item.path for item in diagnosis.tried}

    def test_no_module_that_can_only_lose_everything(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Slimming would leave it as it was, so this does too."""
        real = diagnosis_module.slim_module

        def fake(
            source: bytes,
            settings: Settings,
            path: PurePosixPath,
            needed: Collection[int],
            target: Target,
        ) -> bytes:
            if needed and path.name == "many.py":
                raise CannotSlimError
            return real(source, settings, path, needed, target)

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
            assert path.read_bytes() != before, "nothing was removed"
            trial.remove(items[1:])
            assert path.read_bytes() == before, "the module is not the original"


class TestImporting:
    """Importing every module shows what is needed, and which line needs it."""

    def test_finds_nothing_if_nothing_is_needed(
        self, tmp_path: Path, subtests: pytest.Subtests
    ) -> None:
        """A module that never could be imported doesn't get in the way."""
        wheel = build_wheel(tmp_path, {"greetings/broken.py": "import not_installed"})
        diagnosis = diagnose_wheel(wheel, None, ALL)
        with subtests.test("everything was tried, and nothing is needed"):
            assert diagnosis.tried
            assert diagnosis.needs == ()
        with subtests.test("the broken module is reported"):
            assert diagnosis.not_importable == ("greetings.broken",)
        with subtests.test("the wheel is as small as slimming makes it"):
            assert diagnosis.size_without_needs == diagnosis.report.new_size
            assert diagnosis.report.savings > 0

    def test_finds_each_docstring_and_why(
        self, tmp_path: Path, subtests: pytest.Subtests
    ) -> None:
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

        with subtests.test("the needs"):
            assert found(diagnosis.needs) == [
                ("greetings/many.py", 11, "f3"),
                ("greetings/many.py", 53, "f17"),
                ("greetings/many.py", 56, "f18"),
            ]
        with subtests.test("each was announced when it was found"):
            assert tuple(seen) == diagnosis.needs

        one, two, three = (need.problem for need in diagnosis.needs)
        with subtests.test("the line that reads the first two"):
            assert one == two
            assert (one.module, one.path, one.line, one.code) == (
                "greetings.reader",
                "greetings/reader.py",
                5,
                "return function.__doc__.split()[0]",
            )
            assert one.message.startswith("AttributeError: 'NoneType'")
        with subtests.test("the line that reads the third"):
            assert three.line == 8
            assert three.message.startswith("ValueError")

        with subtests.test("the new wheel works like the original"):
            new = written(diagnosis.report)
            assert verify_wheel(wheel, new).differences == ()
        with subtests.test("what is needed costs a part of the savings"):
            assert diagnosis.size_without_needs < diagnosis.report.new_size
            assert diagnosis.report.new_size < diagnosis.report.size

    def test_finds_files_and_comments(
        self, tmp_path: Path, subtests: pytest.Subtests
    ) -> None:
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
        with subtests.test("the needs"):
            assert found(diagnosis.needs) == [
                ("greetings/tests/names.csv", None, ""),
                ("greetings/many.py", COMMENTS, ""),
            ]
        files = read_wheel(written(diagnosis.report))
        with subtests.test("the file that is opened stays"):
            assert "greetings/tests/names.csv" in files
        with subtests.test("the other tests go"):
            assert "greetings/tests/test_core.py" not in files

    def test_code_that_does_something_after_all(self, tmp_path: Path) -> None:
        """An assert should not change anything, but nothing prevents it."""
        files = {
            "greetings/a.py": "found = [1]\nassert found.pop()  # note\n",
            "greetings/b.py": "from greetings.a import found\n1 / (not found)\n",
        }
        settings = Settings(comments=("all",), code=("asserts",))
        diagnosis = diagnose_wheel(build_wheel(tmp_path, files), None, settings)
        assert found(diagnosis.needs) == [("greetings/a.py", CODE, "")]

    def test_keeps_one_of_two_that_can_replace_each_other(self, tmp_path: Path) -> None:
        """One of these two is enough, so only one has to stay."""
        reader = "from greetings.many import f3, f9\nassert f3.__doc__ or f9.__doc__"
        wheel = build_wheel(
            tmp_path, {"greetings/many.py": MANY, "greetings/reader.py": reader}
        )
        diagnosis = diagnose_wheel(wheel, None, ALL)
        assert found(diagnosis.needs) == [("greetings/many.py", 29, "f9")]

    def test_lost_name_has_no_line_to_point_to(self, tmp_path: Path) -> None:
        """Nothing fails, so there is no place to point to."""
        source = 'def f():\n    """Do."""\n    return 1\nif f.__doc__:\n    y = 1\n'
        wheel = build_wheel(tmp_path, {"greetings/a.py": source})
        diagnosis = diagnose_wheel(wheel, None, ALL)
        [need] = diagnosis.needs
        assert need.problem == Problem("lost y", "greetings.a")

    def test_shows_a_line_of_any_module(self, tmp_path: Path) -> None:
        """It is empty if it isn't there, for example in a file that was made later."""
        wheel = build_wheel(tmp_path, {"greetings/a.py": b"  one\n  \xff\n  three"})
        with open_wheel(wheel, ALL) as contents:
            trial = _Trial(tmp_path, contents, ALL)
        lines = [trial.line("greetings/a.py", number) for number in range(5)]
        assert lines == ["", "one", "\ufffd", "three", ""]
        assert trial.line("other.py", 1) == ""

    def test_refuses_a_package_that_can_not_be_imported(self, tmp_path: Path) -> None:
        """Without imports or a command there is nothing to go by."""
        files = dict.fromkeys(
            ["greetings/__init__.py", "greetings/a.py"],
            '"""Doc."""\nimport not_installed',
        )
        with pytest.raises(DiagnosisError, match="are the dependencies installed"):
            diagnose_wheel(build_wheel(tmp_path, files), None, ALL)


class TestCommand:
    """A command, such as the tests of a package, finds what only shows in use."""

    def test_finds_what_only_shows_in_use(self, tmp_path: Path) -> None:
        """Every module can be imported here, but a test needs a docstring."""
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

    def test_may_use_modules_that_never_change(self, tmp_path: Path) -> None:
        """To see what it uses, all modules are broken for a moment, then repaired."""
        files = {"greetings/plain.py": "x = 1\n", "greetings/many.py": MANY}
        wheel = build_wheel(tmp_path, files)
        code = "import greetings.plain, greetings.many as m; m.f7.__doc__[0]"
        diagnosis = diagnose_wheel(wheel, None, ALL, f'{PYTHON} -c "{code}"')
        assert found(diagnosis.needs) == [("greetings/many.py", 23, "f7")]

    @pytest.mark.parametrize(
        ("command", "message"),
        [
            pytest.param(
                f'{PYTHON} -c "raise SystemExit(3)"',
                "already fails with .*: exit code 3",
                id="always fails",
            ),
            pytest.param(
                f"{PYTHON} -c \"import os; os.write(1, b'one\\ntwo \\xff\\n'); 1 / 0\"",
                "wheel: ZeroDivisionError: division by zero",
                id="always fails with a traceback",
            ),
            pytest.param(
                f"{PYTHON} -c \"print('x'); print('ERROR a'); print('y'); exit(1)\"",
                "wheel: ERROR a$",
                id="always fails with an error between other output",
            ),
            pytest.param(
                f'{PYTHON} -c "pass"', "doesn't use the wheel", id="never fails"
            ),
        ],
    )
    def test_is_refused_if_it_can_not_tell_the_difference(
        self, tmp_path: Path, command: str, message: str
    ) -> None:
        """It has to work with the original wheel, and fail with a broken one."""
        with pytest.raises(DiagnosisError, match=message):
            diagnose_wheel(build_wheel(tmp_path), None, ALL, command)
