---
render_macros: true
---

{# The names come from the lists in src/slimify, so change them there. #}

# What slimify recognizes

Slimify knows files, comments and code by their names. These are all of them. The guide to [slim a wheel](../guides/slimming.md) explains what happens with each kind.

If a name is missing, [tell us](../contributing/issues.md). Until then, `--remove` and patterns such as `--comments "# region*"` cover the rest.

## Files

A file with one of these names looks unnecessary. It still stays if [the package seems to use it](../guides/problems.md#a-file-that-should-go-is-still-there).

| Category | Directories | Files |
| --- | --- | --- |
| `bytecode` | `__pycache__` | `*.pyc` and `*.pyo`, if the `.py` file is there too |
| `tests` | {{ names(rules.TEST_DIRECTORIES) }} | `conftest.py`, and `test_*.py` and `*_test.py` if they define tests |
| `leftovers` | {{ names(rules.LEFTOVER_DIRECTORIES) }} | {{ names(rules.LEFTOVER_FILES) }} |
| `docs` | {{ names(rules.DOC_DIRECTORIES) }} | {{ names(rules.DOC_NAMES) }}, alone or with {{ names(rules.DOC_SUFFIXES) }} behind it, in capitals or not |
| `sources` | | Everything that ends in {{ names(rules.SOURCE_SUFFIXES) }}, except in a directory called `include` |

If several fit, the first one in the table counts. A directory with a `SKILL.md` holds [instructions for coding agents](../guides/slimming.md#instructions-for-coding-agents), and stays with everything in it, except for bytecode. That doesn't count for a `SKILL.md` at the top of the package itself. A file defines tests if it has a function that starts with `test`, or a class that starts with `Test` or ends in `Test` or `Tests`, at the top level.

[`slimify inspect`](../guides/makeup.md) calls files that end in {{ names(makeup.COMPILED_SUFFIXES) }} compiled code. A name such as `libwords.so.2` counts too.

## Comments for tools

`--comments directives` removes comments that start with one of these names and a colon, such as `# ruff: noqa`:

{{ names(comment_rules.TOOLS) }}, `pragma`

It also removes those that start with one of these, with or without something behind it:

{{ names(comment_rules.MARKERS) }}

Capitals make no difference. In a type stub, comments for type checkers stay.

## TODOs

`--comments todos` removes comments that start with `TODO`, `FIXME`, `XXX` or `HACK`, in capitals or not. Signs such as `!` and `-` in front of the word don't matter.

## Licence notices

A comment belongs to a notice if it, or a line of the same block, has one of these: `copyright`, `licence`, `license`, `SPDX-`, `©`, or `(c)` with a year. Capitals make no difference. All comments above the first line of code are one block. So a comment that only mentions a licence stays too, because losing a notice by mistake is worse.

## Sections of docstrings

`--docstrings sections` removes a section with one of these titles. In the Google style a colon follows, and in the NumPy style a line of dashes:

{{ names(trim.SECTIONS) }}

In the Sphinx style, it removes these fields, as in `:param name:`:

{{ names(trim.FIELDS) }}

Other sections stay, such as `Note` and `Example`.

`--docstrings doctests` removes examples that start with `>>>`. If nothing is left below the title {{ names(trim.EXAMPLE_TITLES) }}, the title goes too, and so does a code block with nothing left in it.

Slimify only shortens docstrings with three quotes on each side. Those with one are almost always a single line, which would stay anyway. `all` removes both.

## Docstrings of commands

The docstring of a function stays if it has one of these decorators, also as a method, as in `@app.command()`:

{{ names(source.COMMAND_DECORATORS) }}

## Debug logs

`--code debug-logs` removes a call of `debug` on something that is called `log`, `logger` or `logging`. Underscores and words in front are fine, as in `_logger`, `audit_log` or `self.logger`.

If the message calls something else than these functions, it stays, because that call may do more than make a text:

{{ names(code.HARMLESS_CALLS) }}

The methods {{ names(code.HARMLESS_METHODS) }} of a text between quotes are fine too, as in `", ".join(names)`.

## Type hints and decorators

`--code function-hints` leaves functions with a decorator alone, because it may read the hints. These don't:

{{ names(code.HARMLESS_DECORATORS) }}

## Asserts in tests

`--code asserts` leaves asserts in test files alone, and in modules or directories called {{ names(code.TESTING_DIRECTORIES) }}.

## Versions and systems

`--code other-versions` and `other-systems` read where a wheel can be installed from the end of its name. These are the systems that slimify knows:

| The last part of the name starts with | `sys.platform` | `os.name` |
| --- | --- | --- |
{% for start, system in target.SYSTEMS.items() -%}
| `{{ start }}` | `{{ system.sys_platform }}` | `{{ system.os_name }}` |
{% endfor %}
If the name has a version or a system, these kinds are [automatic](../guides/slimming.md#code-that-goes-by-itself): {{ names(code.AUTOMATIC) }}.

With any other name, `other-systems` removes nothing. `py311` and wheels for the stable ABI, `abi3`, are for that version and all later ones, and `cp311` is only for Python 3.11.

## Build backends

Slimify [suggests settings](../guides/backends.md#leave-tests-out-from-the-start) for wheels that say that they were made by one of these:

{{ names(advice.BACKENDS) }}
