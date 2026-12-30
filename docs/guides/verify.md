# Compare two wheels

`slimify verify` imports every module of both wheels, and exits with 1 if a module stops working or loses a name.

```console
--8<-- "tests/usage/verify.console"
```

This runs the code of the package, so its dependencies have to be installed in the same environment as slimify. Modules that can't be imported from the first wheel either are listed, and don't count.

To find out which docstrings or files cause a difference, use [`slimify diagnose`](diagnose.md).

Importing is a first check. To be sure, install the slimmed wheel and run your own tests against it.
