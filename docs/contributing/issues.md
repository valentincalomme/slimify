---
render_macros: true
---

{# The forms and their texts come from .github/ISSUE_TEMPLATE, so change them there. #}

# Raise an issue

You don't have to write code to help. A clear issue saves others the same search, and many changes start with one.

## Pick a form

First look whether someone [raised it already](https://github.com/valentincalomme/slimify/issues?q=is%3Aissue). If so, add what you know there. If not, open a new one:

| Form | Use it when |
| --- | --- |
{% for name, text, address in issue_forms -%}
| [{{ name }}]({{ address }}) | {{ text }} |
{% endfor %}

Is it a security problem? Then [report it privately](https://github.com/valentincalomme/slimify/security/policy) instead.

## Make it easy to act on

- **One issue for each problem.** Two problems are rarely solved at the same time.
- **Say what you wanted to reach**, not only what went wrong. There may be another way.
- **Make sure that others can repeat it.** [Report a bug](../guides/problems.md#report-a-bug) explains what is needed for that.
- **Read what you paste.** Everyone can see an issue, and logs can have names that you want to keep private.

## Solve it yourself

You are welcome to. For a bug or a mistake in the documentation, you can open a pull request right away. If your change adds an option or changes a default, raise an issue first, so that you don't build something that doesn't fit. [Make your first change](first-change.md) shows how it works.
