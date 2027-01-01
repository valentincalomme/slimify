# Write tests

## Which test goes where

| Place | What it tests | Speed |
| --- | --- | --- |
| `tests/test_*.py` | One module each, with small wheels and sources that the test makes itself | Fast |
| `tests/source` | Removing comments, docstrings and parts of the code, with code before and after | Fast |
| `tests/cli` | The commands: a file for each, and one for what they print | Fast |
| `tests/test_in_sync.py` | Facts that are written in more than one file, such as the supported versions of Python | Fast |
| `tests/properties` | Rules that hold for every input, with examples that Hypothesis makes up | Fast |
| `tests/test_repeatable.py` | That slimming always gives the same result, and that slimming twice changes nothing | Fast |
| `tests/docs` | The code in `docs` that fills the pages, without building the site | Fast |
| `tests/test_action.py` | The script in `action.yml`, run as GitHub does | Fast |
| Examples in docstrings | That the example is right | Fast |
| `tests/usage` | Everything that the documentation shows | Fast, except for a few that build packages |
| `tests/e2e` | That slimmed wheels install and work, with real packages from PyPI | Slow |

If you find a bug that you can't fix now, or want to write the tests first, mark them as [expected failures](#expected-failures).

Start with a fast test. Add one in `tests/e2e` when the question is whether pip, Python or a real package accepts the result. `tests/demo.py` makes the wheel of `greetings`, the example package in most tests and pages.

These tests carry the most weight, so be careful when you change them:

- Every kind of comment and docstring is removed from an example, and the code before and after is compared.
- The standard library of Python is slimmed, and has to stay the same program.
- The test suites of a few real packages run against their slimmed wheels.
- Slimify slims itself, and the slimmed copy has to pass the tests and give the same result.

## Make a test tell what should happen

Someone who only reads the names in a test file should learn what slimify does, and someone who sees a failure in CI should know what is wrong without opening the test. The names together tell a story:

```text
tests/test_trim.py::TestSections::test_go_in_every_style[numpy]
tests/test_trim.py::TestSections::test_end_where_other_text_starts[google]
tests/test_trim.py::TestLiterals::test_keep_their_quotes[r"""]
```

**Group tests in classes.** A class is about one subject, and its docstring says what matters about it. Its tests go from what usually happens to the exceptions. A file about a single subject doesn't need a class. Neither do tests that have nothing in common.

**Split a file when it gets long.** Around 400 lines is a good moment to look for a second subject in it. Move that to a file of its own, or make a folder with a file for each part, such as `tests/cli`. Fixtures that they share go in its `conftest.py`. If a file is only long because one subject needs many cases, leave it whole.

**Name the behaviour, not the function.** `test_never_promises_too_much` says more than `test_message`. The docstring says why it matters, or what the name leaves out.

**Name the cases of a parametrized test** if the values don't speak for themselves. `[docstrings0]` or `[1000-761]` tells nobody what broke:

```python
pytest.param(1000, 761, "23% smaller", id="23.9% is rounded down"),
```

**Use subtests to check several things about one result.** A failure in one doesn't hide the others, and each has a name:

```python
def test_removes_only_files_by_default(tmp_path: Path, subtests: pytest.Subtests) -> None:
    report = slim_wheel(build_wheel(tmp_path), tmp_path / "out")
    with subtests.test("the tests are gone"):
        assert {file.path for file in report.removed} == TESTS
    with subtests.test("no code is changed"):
        assert report.changed == ()
```

If the cases don't share a result, use `parametrize`. Those run on their own, so you can start a single one. Don't use subtests with Hypothesis, which runs a test many times.

**Say what is wrong when an assertion fails.** pytest shows both sides of a comparison, and often that is enough. Add a message when it isn't, as for a number, something that is true or false, or a check in a loop:

```python
assert len(result) < len(source), "nothing was removed"
```

Two of these rules are settings: pytest refuses two cases with the same name, and Ruff wants a docstring for every test and class.

## Coverage

The tests have to cover every line and every branch, and `just coverage` fails below 100%. Tests that install wheels or start other test suites are left out of that, so the fast tests have to do it by themselves. This is about the package and the Python code in `docs`. If a line can't be reached, remove it. Comments such as `pragma: no cover` have no effect here, and neither do the exceptions that Coverage.py makes by default, so 100% means every line.

## Slow tests

Slow tests run the test suites of other packages, or that of slimify itself, before and after slimming. Mark such a test with `@pytest.mark.slow`.

A pull request runs the slow tests on Linux, with the lowest and highest versions. The other tests run there on every Python version, and on macOS and Windows on the oldest and newest. A release and a weekly run do everything everywhere. If a test fails there but passed in your pull request, `just test-on` runs the same tests for one version of Python.

## Property tests

Property tests are in `tests/properties` and `tests/test_repeatable.py`. [Hypothesis](https://hypothesis.readthedocs.io) makes up input and looks for an example that breaks a rule. Add one when you can say what is always true, such as "a slimmed wheel holds everything that the report doesn't mention", or when there is something to compare with, such as pip. When it finds a bug, add that example to an ordinary test too. Pull requests use the same examples each time, so they never fail by chance. `just explore` tries 5,000 new examples for each test. Run it after you change what they test. CI runs it every week, and before a release.

## Expected failures

Expected failures describe what slimify should do but doesn't do yet. Write the test first, and mark it:

```python
@pytest.mark.xfail(raises=AssertionError, reason="the badge rounds 99.6% to 100%, see #12")
```

- When you find a bug, add a test that shows it, even if you don't fix it now. Without a fix, that is a pull request of its own, with a link to the issue in `reason`.
- When you build something new, you can commit the marked tests first. The checks then pass on every commit.
- When the test passes, pytest fails until you remove the mark. So remove it in the commit that makes the test pass, and keep the test.

`raises` makes sure that the test fails for the reason you expect. Any other error is still a failure. For a crash, name the exception instead of `AssertionError`.
