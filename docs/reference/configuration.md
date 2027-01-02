---
render_macros: true
---

{# The table with settings comes from src/slimify/_options.py, so change the texts there. #}

# Configuration

Settings come from four places. Each one wins over the next:

1. options on the command line
2. environment variables
3. a file in the current directory
4. the defaults

## In a file

Slimify uses the first of these files that exists in the current directory:

{% for file in config_files -%}

1. `{{ file }}`{{ ", if it has a `tool.slimify` table" if file == "pyproject.toml" else "" }}
{% endfor %}
Except for `pyproject.toml`, this is the order in which [mise](https://mise.jdx.dev/configuration.html#mise-toml) ranks its own files in a directory. If there are several, every command warns that the others are ignored. Unlike mise, slimify doesn't combine files, and doesn't look in your home directory or the directories above. So a wheel comes out the same for everyone who builds the project. Use `--config FILE` for a file in another place.

=== "slimify.toml"

    ```toml
    --8<-- "tests/usage/slimify.toml"
    ```

=== "pyproject.toml"

    ```toml
    --8<-- "tests/usage/pyproject.toml"
    ```

A key or value that slimify doesn't know is an error, so a typing mistake never passes unnoticed. For a pattern that matches no file, slimify prints [a warning](../guides/slimming.md#choose-files-yourself).

## In the environment

```console
--8<-- "tests/usage/environment.console"
```

Separate values with commas, as in `SLIMIFY_KEEP="greetings/tests/*,greetings/docs"`.

## Colour and progress

In a terminal, slimify prints in colour, and shows how far it is when something takes longer than a moment. Both are left out when the output goes to a file or another program, and `--json`, `--markdown` and badges never have colours.

| Variable | What it does |
| --- | --- |
| [`NO_COLOR=1`](https://no-color.org) | Never use colours |
| [`FORCE_COLOR=1`](https://force-color.org) | Use colours everywhere, for example in the log of a GitHub workflow |
| `TERM=dumb` | Use no colours and show no progress, for a terminal that only prints text |

If both of the first two are set, `NO_COLOR` wins. With `--verbose`, the log takes the place of the progress. Progress goes to stderr, so it never ends up in a report.

## See which settings are used

`slimify config` shows every setting that slimify uses here, where it comes from, and what it replaces:

```toml title="slimify.toml"
--8<-- "tests/usage/config/slimify.toml"
```

```console
--8<-- "tests/usage/config/config.console"
```

To see the settings of another command, give its options for settings to `config` too.

The output is a settings file itself. Whoever saves it as `slimify.toml` has the same settings, which is why [bug reports](../guides/problems.md#report-a-bug) ask for it. Of `index-url` it only shows the server, because the rest can hold a password.

## All settings

Each setting is also an option with the same name, and this is what the option does. By default none of them is set. Then unnecessary files go, and [code that can't run](../guides/slimming.md#code-that-goes-by-itself) where the wheel does, and there is no limit on the size.

| Key | Variable | Meaning |
| --- | --- | --- |
{% for key, variable, help in settings -%}
| `{{ key }}` | `{{ variable }}` | {{ help }} |
{% endfor %}
[Slim a wheel](../guides/slimming.md) explains the first five, [Limit the size](../guides/limits.md) those about size and dependencies, [Keep internal notes private](../guides/privacy.md#let-slimify-guard-it) `forbid-comments`, and [Use a private index](../guides/private-index.md) the last one.

One more key, `overrides`, only works in a file. It holds [settings for some files](../guides/slimming.md#settings-for-some-files), such as a module that keeps its comments.

A list replaces the list from a lower place, it does not add to it. Use `none` to empty one, as in `--comments none`. `code` is the exception: some of its values are automatic, so `none` [can stand in front of others](../guides/slimming.md#code-that-goes-by-itself), and switches that off. In a file, a list with one value can also be written as text, as in `comments = "all"`.

`keep` and `remove` hold patterns, and those are different in two ways, because the name of a file can be any text. In a file they are always a list, as in `keep = ["greetings/tests"]`, and `none` is a pattern like any other. To empty them in a file, use `keep = []`.

An empty variable counts as one that isn't set.

### Sizes

A size is a number with a unit: `B`, `kB`, `MB` or `GB`. These are units of 1000, as on PyPI, so `1.5MB` is 1,500,000 bytes. Capitals and a space in front of the unit make no difference. A number without a unit is in bytes, and a file can also hold it without quotes, as in `max-size = 500000`.
