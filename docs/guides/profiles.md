---
render_macros: true
---

# Choose your settings

Without settings, slimify removes unnecessary files, and [code that can't run](slimming.md#code-that-goes-by-itself) where the wheel does. That is a good place to start for every package. This page helps you to decide whether to go further.

## What belongs in a wheel?

A wheel is for people who use the package. Those who work on it have the repository. So ask for each part who would miss it:

| Part | Who would miss it | Advice |
| --- | --- | --- |
| Tests | Almost nobody. Some packages offer theirs to others, such as pandas with `pandas.tests.extension` | Remove them, unless others import them |
| Comments for tools, such as `noqa` | Nobody, the tools run on the repository | Remove them |
| Other comments | People who read the installed code, for example in a debugger | Your choice. The program stays the same, unless it reads its own source |
| Code for other versions or systems | Nobody, it can't run | Nothing to do: it goes by itself if the name of the wheel says where it runs |
| Asserts, debug logs and type hints | People who look for a bug, and type checkers | [Your choice](slimming.md#parts-of-the-code), and only with a check |
| Docstrings of private code | People who read the installed code | Your choice |
| Docstrings of public code | Everyone who uses the package in an editor, or calls `help()` | Keep at least the first paragraph in a library |

The [table on the home page](../index.md#what-to-expect) shows what each step saved for a few well-known packages.

## A command line tool

Nobody imports it, so nobody sees its docstrings in an editor. Remove all of them:

```toml title="pyproject.toml"
--8<-- "tests/usage/profiles/tool.toml"
```

Slimify keeps the docstrings that Click and Typer show as help, and that of a module that uses its own `__doc__`. Other ways to turn a docstring into help need a check, so [compare the wheels](verify.md).

## A library

People see the docstrings of public functions while they write code. Keep those, and remove what only you see:

```toml title="pyproject.toml"
--8<-- "tests/usage/profiles/library.toml"
```

If editors matter less than size, add `sections`, which removes the lists of arguments and return values. The editor still shows names and types, because those are in the code.

## A library with tests that others use

If other packages import your tests, or run them after installation, tell slimify to leave them alone:

```toml title="pyproject.toml"
--8<-- "tests/usage/profiles/testing.toml"
```

`keep` also takes a single directory or file, so the other tests can still go.

## A package for one place, such as a container

If you build a wheel only to install it in your own image, no one reads it. Use the settings for a command line tool. Run your own tests against the slimmed wheel, because then you know that everything you use works.

## A package from a private repository

Tests and comments can tell outsiders about open bugs, customers and plans. Then size isn't the main reason to remove them. [Keep internal notes private](privacy.md) has the settings, and what else to look at, such as the source distribution.

## On slimify itself

This is how much smaller slimify's own wheel gets with each choice:

| Setting | Smaller by |
| --- | ---: |
{% for value in comments -%}
| `--comments {{ value }}` | {{ measure_itself(comments=value) }} |
{% endfor -%}
{% for value in docstrings -%}
| `--docstrings {{ value }}` | {{ measure_itself(docstrings=value) }} |
{% endfor -%}
| `--docstrings private:all` | {{ measure_itself(docstrings="private:all") }} |
| `--comments all --docstrings all` | {{ measure_itself(comments="all", docstrings="all") }} |

The wheel on PyPI is made with the settings below. Most people use slimify as a command, so little of its docstrings stays: the first line of the public ones, for those who use it from Python. Of the code itself, everything goes that nobody misses.

```toml title="pyproject.toml"
--8<-- "pyproject.toml:slimify"
```

## When you are not sure

Look at what a step saves before you choose it:

```console
--8<-- "tests/usage/dry_run.console"
```

If it is little, leave it out. Each step that you skip is one thing less to check.

[Slim a wheel](slimming.md) explains every choice, and [Configuration](../reference/configuration.md) shows where settings can be.
