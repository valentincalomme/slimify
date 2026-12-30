# Write tests

## Which test goes where

| Place | What it tests | Speed |
| --- | --- | --- |
| `tests/test_*.py` | One module each, with small wheels and sources that the test makes itself | Fast |
| `tests/test_in_sync.py` | Facts that are written in more than one file, such as the supported versions of Python | Fast |
| `tests/test_properties.py` | Rules that hold for every input, with examples that Hypothesis makes up | Fast |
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

## Coverage

The tests have to cover every line and every branch, and `just coverage` fails below 100%. Tests that install wheels or start other test suites are left out of that, so the fast tests have to do it by themselves. If a line can't be reached, remove it instead of excluding it.

## Slow tests

Slow tests run the test suites of other packages, or that of slimify itself, before and after slimming. Mark such a test with `@pytest.mark.slow`.

A pull request runs the slow tests on Linux, with the lowest and highest versions. The other tests run there on every Python version, and on macOS and Windows on the oldest and newest. A release and a weekly run do everything everywhere. If a test fails there but passed in your pull request, `just test-on` runs the same tests for one version of Python.

## Property tests

Property tests are in `tests/test_properties.py`. [Hypothesis](https://hypothesis.readthedocs.io) makes up input and looks for an example that breaks a rule. Add one when you can say what is always true, such as "a slimmed wheel holds everything that the report doesn't mention", or when there is something to compare with, such as pip. When it finds a bug, add that example to an ordinary test too. Pull requests use the same examples each time, so they never fail by chance. `just explore` tries 5,000 new examples for each test. Run it after you change what they test. CI runs it every week.

## Expected failures

Expected failures describe what slimify should do but doesn't do yet. Write the test first, and mark it:

```python
@pytest.mark.xfail(raises=AssertionError, reason="the badge rounds 99.6% to 100%, see #12")
```

- When you find a bug, add a test that shows it, even if you don't fix it now. Without a fix, that is a pull request of its own, with a link to the issue in `reason`.
- When you build something new, you can commit the marked tests first. The checks then pass on every commit.
- When the test passes, pytest fails until you remove the mark. So remove it in the commit that makes the test pass, and keep the test.

`raises` makes sure that the test fails for the reason you expect. Any other error is still a failure. For a crash, name the exception instead of `AssertionError`.
