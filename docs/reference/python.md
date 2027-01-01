# Use it from Python

Every command is also a function. This page has an example of each. [The Python reference](api.md) lists all their parameters, and every field of what they return.

## Slim a wheel

```python
--8<-- "tests/usage/test_api.py:slim"
```

Without a directory, nothing is written and the report is the same. To replace a wheel, pass the directory that it is in.

`report.skipped` lists modules that slimify left as they were, with the reason. `report.reads_docstrings` lists modules that may notice that docstrings changed. `report.unmatched` lists patterns in the settings that match no file.

## List unnecessary files

```python
--8<-- "tests/usage/test_api.py:inspect"
```

## See what a wheel is made of

```python
--8<-- "tests/usage/test_api.py:makeup"
```

Sizes are in bytes. `makeup.symbols` and `makeup.copies` have what [another build could leave out](../guides/compiled.md).

## Find the comments that are left

```python
--8<-- "tests/usage/test_api.py:comments"
```

The settings say which comments to look for. `report.unreadable` lists modules that this version of Python can't read.

## Count the dependencies

```python
--8<-- "tests/usage/test_api.py:dependencies"
```

Sizes are in bytes. `freed` is what would no longer be downloaded without that dependency.

## See why a wheel grew

```python
--8<-- "tests/usage/test_api.py:compare"
```

Sizes are in bytes. `comparison.parts` has the same for each kind of content.

## Chart the size of every release

```python
--8<-- "tests/usage/test_api.py:history"
```

Sizes are in bytes. `history.skipped` lists releases with a wheel that can't be measured.

## Compare two wheels

This runs the code of the package.

```python
--8<-- "tests/usage/test_api.py:verify"
```

With `command="pytest"`, that has to succeed with both wheels too.

If the package needs others, install those in a directory first. This also shows how to get a wheel from an index:

```python
--8<-- "tests/usage/test_api.py:install"
```

## Find what a package needs

This runs the code of the package, many times.

```python
--8<-- "tests/usage/test_api.py:diagnose"
```

With `command="pytest"`, that has to succeed too.

## Make a badge

```python
--8<-- "tests/usage/test_api.py:badge"
```

## Use the settings of the project

This reads the same files and environment variables as the command line.

```python
--8<-- "tests/usage/test_api.py:settings"
```

## Logging

The functions print nothing. They use the standard `logging` module, with loggers below `slimify`:

```python
--8<-- "tests/usage/test_api.py:logging"
```

## Errors

`InvalidWheelError` from `slimify.inspection` means that a file is not a wheel that slimify can read or rewrite. `SettingsError` from `slimify.settings` means that a setting is not understood. `DependencyError` from `slimify.dependencies` means that the dependencies or releases can't be found. `DiagnosisError` from `slimify.diagnosis` means that the original wheel doesn't work here, so nothing can be compared with it. `VerificationError` from `slimify.verification` means that the command fails with the original wheel, or doesn't use it.
