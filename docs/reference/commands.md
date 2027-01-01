---
render_macros: true
---

{# The commands and their texts come from src/slimify/_options.py, so change them there. #}

# Command reference

{{ parser.epilog }}

[Slim a wheel](../guides/slimming.md) explains what you can remove, and [Configuration](configuration.md) shows how to keep settings in a file. `slimify --version` shows the version, and every command takes `--help`, which says the same as this page.

{% for command in commands %}
## `{{ command.prog }}`

{{ command.description }}

```text
{{ command.format_usage().strip() }}
```

{% for title, rows in tables(command) %}
| {{ title }} | Meaning |
| --- | --- |
{% for name, help in rows.items() -%}
| `{{ name }}` | {{ help }} |
{% endfor %}
{% endfor %}
{% endfor %}

## What `--json` prints

The fields have the names and the meaning of those in the [Python reference](api.md). Sizes are in bytes, percentages have at most two decimals, and what is not there is `null`.

| Command | What it prints |
| --- | --- |
| `inspect` | A list with one object for each wheel. It has the fields of [`Report`](api.md#slimify.inspection.Report) and [`Makeup`](api.md#slimify.makeup.Makeup). With `--dependencies`, those of [`Dependencies`](api.md#slimify.dependencies.Dependencies) are under `dependencies` |
| `slim` | A list with one object for each wheel, with the fields of [`SlimReport`](api.md#slimify.slimming.SlimReport). With `--verify`, those of [`Verification`](api.md#slimify.verification.Verification) are under `verification` |
| `compare` | One object, with the fields of [`Comparison`](api.md#slimify.comparison.Comparison) |
| `history` | One object, with the fields of [`History`](api.md#slimify.history.History). Dates are in UTC, in the format of ISO 8601 |
| `diagnose` | One object, with the fields of [`Diagnosis`](api.md#slimify.diagnosis.Diagnosis), and the sizes of the wheel without everything that isn't needed. `tried` is a number here. Each of the `needs` has a `kind`, which is `file`, `docstring`, `comments` or `code`, and a `tip` |

A wheel that can't be read is missing from the list, and the message about it goes to stderr. So look at the exit code too.
