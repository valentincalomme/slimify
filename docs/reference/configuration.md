# Configuration

Settings come from four places. Each one wins over the next:

1. options on the command line
2. environment variables
3. a file in the current directory
4. the defaults

## In a file

Slimify uses the first of these files that exists: `slimify.toml`, `.slimify.toml`, and `pyproject.toml` if it has a `tool.slimify` table. Files are not combined. Use `--config FILE` for a file in another place.

=== "slimify.toml"

    ```toml
    --8<-- "tests/usage/slimify.toml"
    ```

=== "pyproject.toml"

    ```toml
    --8<-- "tests/usage/pyproject.toml"
    ```

A key or value that slimify doesn't know is an error, so a typing mistake never passes unnoticed.

## In the environment

```console
--8<-- "tests/usage/environment.console"
```

Separate values with commas, as in `SLIMIFY_KEEP="greetings/tests/*,greetings/docs"`.

## All settings

| Key | Variable | Values | Default |
| --- | --- | --- | --- |
| `comments` | `SLIMIFY_COMMENTS` | `directives`, `todos`, `all`, or patterns that start with `#` | none |
| `docstrings` | `SLIMIFY_DOCSTRINGS` | `sections`, `doctests`, `details` or `all`, if you like with a scope as in `private:all` | none |
| `keep` | `SLIMIFY_KEEP` | patterns of files to leave alone | none |
| `remove` | `SLIMIFY_REMOVE` | patterns of extra files to remove | none |
| `max-size` | `SLIMIFY_MAX_SIZE` | a size such as `500kB` or `2MB`, for `slimify check` | no limit |
| `max-total-size` | `SLIMIFY_MAX_TOTAL_SIZE` | the same, for the wheel and its dependencies together | no limit |
| `include-dependencies` | `SLIMIFY_INCLUDE_DEPENDENCIES` | names of packages, the only ones to count for the total | all |
| `exclude-dependencies` | `SLIMIFY_EXCLUDE_DEPENDENCIES` | names of packages that don't count for the total | none |

[Slim a wheel](../guides/slimming.md) explains the first four, and [Limit the size](../guides/limits.md) explains the others.

A list replaces the list from a lower place, it does not add to it. Use `none` to empty one, as in `--comments none`. In a file, a list with one value can also be written as text, as in `comments = "all"`.
