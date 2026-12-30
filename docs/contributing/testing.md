# Tests and documentation

[Workflow and rules](workflow.md#tests) has the commands and the rule that every line and branch is covered. This page explains which kind of test to write, and how the examples in the documentation work.

## Which test goes where

| Place | What it tests | Speed |
| --- | --- | --- |
| `tests/test_*.py` | One module each, with small wheels and sources that the test makes itself | Fast |
| `tests/test_properties.py` | Rules that hold for every input, with examples that Hypothesis makes up | Fast |
| Examples in docstrings | That the example is right | Fast |
| `tests/usage` | Everything that the documentation shows | Fast, except for a few that build packages |
| `tests/e2e` | That slimmed wheels install and work, with real packages from PyPI | Slow |

If you find a bug that you can't fix now, or want to write the tests first, mark them as [expected failures](workflow.md#tests).

Start with a fast test. Add one in `tests/e2e` when the question is whether pip, Python or a real package accepts the result. `tests/demo.py` makes the wheel of `greetings`, the example package in most tests and pages.

These tests carry the most weight, so be careful when you change them:

- Every kind of comment and docstring is removed from an example, and the code before and after is compared.
- The standard library of Python is slimmed, and has to stay the same program.
- The test suites of a few real packages run against their slimmed wheels.
- Slimify slims itself, and the slimmed copy has to pass the tests and give the same result.

## Examples in the documentation

What slimify prints or writes is never copied into a page, because a copy gets old. The example is a file in `tests/usage`, and the page includes it:

````markdown
```console
;--8<-- "tests/usage/slim.console"
```
````

| Kind | What the tests do with it |
| --- | --- |
| `.console` | Run each command that starts with `$`, and compare the output |
| `.toml` | Load it as settings, or build with it |
| `.txt` in `code/` | Compare it with what slimify makes of `original.txt` |
| `.yml` | Run the commands for slimify in it |
| Python between `[start:name]` and `[end:name]` | Run it as part of a test |

Sizes may differ by 5% or a few bytes, because the library that compresses differs between systems.

After a change in what slimify prints, let the tests write the new output. Then read the difference as if someone else had made it, because this accepts whatever slimify does now:

```bash
UPDATE_EXAMPLES=1 just test tests/usage
git diff tests/usage
```

The README is also shown on GitHub and PyPI, which can't include files. Its examples are run too, but you change them by hand.

## Tests that guard the documentation

Tests also fail when the documentation is incomplete:

- a command, option, setting, kind of comment or scope that isn't explained
- a module that is missing from [How slimify is built](architecture.md)
- a page that isn't in the navigation
- an example that no page shows

## Add a page

1. Decide who it is for. How to use slimify goes in `docs`. How it works inside goes in `docs/contributing`.
2. Write the page, with its examples in `tests/usage`.
3. Add it to `nav` in `zensical.toml`.
4. Look at it with `just serve-docs`, and run `just docs`, which fails on broken links.

Each push to `main` publishes the documentation.
