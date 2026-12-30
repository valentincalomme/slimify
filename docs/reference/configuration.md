---
render_macros: true
---

{# The table with settings comes from src/slimify/cli.py, so change the texts there. #}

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

Each setting is also an option with the same name, and this is what the option does. By default none of them is set, so only unnecessary files go and there is no limit on the size.

| Key | Variable | Meaning |
| --- | --- | --- |
{% for key, variable, help in settings -%}
| `{{ key }}` | `{{ variable }}` | {{ help }} |
{% endfor %}
[Slim a wheel](../guides/slimming.md) explains the first four, [Limit the size](../guides/limits.md) those about size and dependencies, [Keep internal notes private](../guides/privacy.md#let-slimify-guard-it) `forbid-comments`, and [Use a private index](../guides/private-index.md) the last one.

One more key, `overrides`, only works in a file. It holds [settings for some files](../guides/slimming.md#settings-for-some-files), such as a module that keeps its comments.

A list replaces the list from a lower place, it does not add to it. Use `none` to empty one, as in `--comments none`. In a file, a list with one value can also be written as text, as in `comments = "all"`.
