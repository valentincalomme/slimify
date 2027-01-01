---
render_macros: true
---

# Compare two wheels

`slimify verify` imports every module of both wheels, and exits with 1 if a module stops working or loses a name.

=== "Recording"

    {{ recording("verify", "A terminal, where slimify slim writes a smaller wheel, and slimify verify finds no differences with the original") }}

=== "Text"

    ```console
    --8<-- "tests/usage/verify.console"
    ```

## What counts as a difference

- A module gives an error when it is imported, and didn't before.
- A name is gone from a module, such as a function. New names are fine.
- The import crashes Python, or takes too long. Slimify imports the modules one after another, and stops the one that is busy after five minutes. It then goes on with the rest.

Modules called `__main__` are left out, because importing them would run the program. So are modules with a name that `import` can't take, such as `my-script.py`.

If no module can be imported from the original, there is nothing to compare, and the exit code is 2. [Messages](../reference/messages.md#comparing-wheels) explains what to do then.

## While you slim

`slimify slim --verify` compares each wheel with its smaller copy, and only writes that copy if nothing is different:

```console
--8<-- "tests/usage/slim_verify.console"
```

Here you don't have to install anything first. Slimify asks pip for the dependencies of the package, and puts them in a temporary directory. It uses wheels only, because building a package would run its code. [The GitHub Action](action.md) does the same with `verify: true`.

## Run your tests too

An import doesn't show whether a function still works when it is called. Your tests do, so give them with `--command`:

```console
--8<-- "tests/usage/verify_command.console"
```

Slimify runs the command with each wheel. It exits with 1 if that succeeds with the original and fails with the smaller one. `--verbose` shows everything that the command prints.

The same option of `slimify slim` writes a wheel only if your tests pass:

```console
$ slimify slim dist/*.whl -o slimmed --docstrings all --verify --command "pytest -x"
```

The command finds the wheel through `PYTHONPATH`, and needs whatever your tests import, such as pytest. Your tests have to be outside of the package, because slimify removes those inside it.

### When the command says nothing

A comparison only means something if the tests can tell a good wheel from a bad one. So slimify first checks two things, and exits with 2 if one of them is wrong:

- **The command succeeds with the original wheel.** If it doesn't, the smaller wheel is not to blame. A dependency may be missing.
- **The command fails when every module of the wheel is broken.** If it still succeeds, it tests your source directory instead of the wheel. This happens when your package is at the top of the repository instead of in `src`. Set `--import-mode=importlib` for pytest, and run it from another directory.

## On slimify itself

Slimify's own wheel, without its comments and docstrings, against the original:

{{ run_on_itself("slimify slim dist/*.whl -o slimmed --comments all --docstrings all", "slimify verify dist/*.whl slimmed/*.whl") }}

## What it needs

`slimify verify` runs the code of the package, so its dependencies have to be installed in the same environment as slimify. Modules that can't be imported from the first wheel either are listed, and don't count.

To find out which docstrings or files cause a difference, use [`slimify diagnose`](diagnose.md).
