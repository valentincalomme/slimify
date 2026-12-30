---
render_macros: true
---

# Compare two wheels

`slimify verify` imports every module of both wheels, and exits with 1 if a module stops working or loses a name.

```console
--8<-- "tests/usage/verify.console"
```

## While you slim

`slimify slim --verify` compares each wheel with its smaller copy, and only writes that copy if nothing is different:

```console
--8<-- "tests/usage/slim_verify.console"
```

Here you don't have to install anything first. Slimify asks pip for the dependencies of the package, and puts them in a temporary directory. It uses wheels only, because building a package would run its code. [The GitHub Action](action.md) does the same with `verify: true`.

## On slimify itself

Slimify's own wheel, without its comments and docstrings, against the original:

{{ run_on_itself("slimify slim dist/*.whl -o slimmed --comments all --docstrings all", "slimify verify dist/*.whl slimmed/*.whl") }}

## What it needs

`slimify verify` runs the code of the package, so its dependencies have to be installed in the same environment as slimify. Modules that can't be imported from the first wheel either are listed, and don't count.

To find out which docstrings or files cause a difference, use [`slimify diagnose`](diagnose.md).

Importing is a first check. To be sure, install the slimmed wheel and run your own tests against it.
