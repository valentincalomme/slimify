---
render_macros: true
---

# Find what a package needs

Most packages work without their docstrings, but often a few of them are used while the code runs. `slimify diagnose` finds exactly those, and shows which line needs them. You can then remove all the others, or change that line so that these can go too.

=== "Recording"

    {{ recording("diagnose", "A terminal, where slimify diagnose finds the line of code that needs a docstring, and writes a wheel that keeps it") }}

=== "Text"

    ```console
    --8<-- "tests/usage/diagnose.console"
    ```

It takes the same settings as [`slimify slim`](slimming.md), and tries everything that those would remove: unnecessary files, comments, docstrings and [parts of the code](slimming.md#parts-of-the-code). The original wheel is not changed.

For example, NumPy 2.6.0 can't be imported without docstrings. Diagnosing it takes about a minute, and shows that only 3 of 1,634 docstrings are needed, all by one `assert` in `numpy/ma/core.py`.

## On slimify itself

{{ run_on_itself("slimify diagnose dist/*.whl --comments all --docstrings all") }}

## Run your tests too

By itself, `diagnose` only imports every module. Give it your tests to find what breaks in use:

```console
$ slimify diagnose dist/*.whl --docstrings all --command "pytest -x"
```

The command finds the wheel through `PYTHONPATH`. It has to use the wheel and not your source directory, and [slimify checks that it does](verify.md#when-the-command-says-nothing).

The command runs many times: about 10 to 15 times for each docstring that is needed. So pick the tests that matter, and leave out tests that sometimes fail for no reason.

## What to do with the result

**Change the code**, if one line needs many docstrings. The most common cases:

| The code | A way to do without |
| --- | --- |
| Expects that there is a docstring, as in `f.__doc__.split()` | Use `(f.__doc__ or "").split()`. This also helps with `python -OO`, which drops all docstrings. |
| Builds one docstring from another | Skip that when the other one is missing |
| Uses the text, for example as help for a command | Give the text as an argument or a constant, and leave the docstring for developers |
| Is a test that compares docstrings | Change the test, or accept that it fails |

**Keep them**, by putting `# slimify: keep` behind the docstrings that are listed. From then on `slimify slim` leaves them alone too. If a module needs many of them, give that module [settings of its own](slimming.md#settings-for-some-files). For files, use the [`keep` setting](../reference/configuration.md).

**Use the wheel** that `-o` writes. It has everything that is needed, and works without changes to the code.

## What it can't find

It only finds what an import or your command runs into. A docstring that is shown to people, such as help in an editor, is not needed by the code, and you have to decide on that yourself.

If one of two docstrings is enough, only one of them is reported.
