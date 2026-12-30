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
