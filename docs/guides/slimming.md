---
render_macros: true
---

# Slim a wheel

`slimify slim` writes a smaller copy of a wheel, under the same name. Say where it goes with one of these:

- `-o DIRECTORY` writes it to another directory.
- `--in-place` replaces the wheel.
- `--dry-run` writes nothing, and reports what would change.

Add `--verify` to write a wheel only if [it still works](verify.md#while-you-slim). You can pass several wheels. A wheel with nothing to remove is copied as it is. You always [get the same result](safety.md#the-same-result-every-time), also when you slim a wheel again.

## Try it first

A dry run does all the work and then throws the result away, so its numbers are exact.

```console
--8<-- "tests/usage/dry_run.console"
```

## Unnecessary files

By default slimify only removes files, and leaves your code as it is. `slimify inspect` lists them.

| Category | Examples |
| --- | --- |
| `tests` | `tests/`, `test/`, `conftest.py`, and `test_*.py` files that define tests |
| `docs` | `docs/`, `examples/`, `benchmarks/`, `README.md` |
| `sources` | `.c`, `.cpp`, `.pyx` and similar, but not headers or `.pxd` files |
| `bytecode` | `__pycache__/`, and `.pyc` files next to their `.py` file |
| `leftovers` | `.gitignore`, `.DS_Store`, and files for the build such as `pyproject.toml`, `setup.py` and `Cargo.toml` |
| `chosen` | files that you asked to remove with `--remove` |

A name alone can mislead: `django.test` is part of Django's public API. So slimify reads the code with `ast`, follows the imports from the rest of the package and from its entry points, and leaves the files it reaches alone. It also leaves most files alone whose name appears in a string in the code, because the package may open them.

## Choose files yourself

Other packages may use your tests, and slimify can't see that. Use `--keep` for files that have to stay, and `--remove` for files that can go too. Both can be repeated, and `--keep` wins.

```console
--8<-- "tests/usage/keep.console"
```

A pattern is compared with the path once installed, such as `greetings/tests/data.csv`. A `*` matches any text, slashes included. The name of a directory covers everything in it. Put patterns between quotes, or your shell may fill them in.

A pattern that matches nothing is often a typing mistake, so slimify warns about it:

```console
--8<-- "tests/usage/unmatched.console"
```

It is only a warning, because a pattern can be right for one wheel and match nothing in the next. If you give several wheels, slimify only names the patterns that match in none of them. `slimify check` doesn't warn about `--remove`, because those files are gone once a wheel is slimmed. Metadata and scripts never match, because slimify leaves those alone.

Files that you keep are not changed either. To leave out only the comments of a file, or only its docstrings, [give it settings of its own](#settings-for-some-files).

## Code

Comments and docstrings only go if you ask for it, and you choose which ones. The examples below all start from this module:

```python
--8<-- "tests/usage/code/original.txt"
```

Lines are left empty rather than removed, so that line numbers in tracebacks still match your repository.

## Comments

`--comments` takes one or more of these, separated by commas, as in `--comments directives,todos`.

| Kind | What goes |
| --- | --- |
| `directives` | Comments for tools, such as `noqa`, `type: ignore`, `pragma: no cover` and `fmt: off`. In `# why  # noqa` the explanation stays. |
| `todos` | Comments that start with `TODO`, `FIXME`, `XXX` or `HACK`, with the lines below that are indented further |
| `all` | All comments |

=== "directives"

    ```python
    --8<-- "tests/usage/code/comments-directives.txt"
    ```

=== "todos"

    ```python
    --8<-- "tests/usage/code/comments-todos.txt"
    ```

=== "all"

    ```python
    --8<-- "tests/usage/code/comments-all.txt"
    ```

This is what each of them does to a function of slimify itself. A line with `-` is the old one, and `+` the new one:

{% for value in comments -%}
=== "{{ value }}"

    {{ change_itself(comments=value) | indent(4) }}

{% endfor %}

For anything else, use a pattern that starts with `#`. For example, `--comments "todos,# region*"` also removes comments that start with `# region`.

These always stay:

- licence and copyright notices, wherever they are
- the `#!` line and the encoding at the top of a file

## Docstrings

`--docstrings` takes one or more parts to remove, separated by commas. What fits depends on your package: editors show docstrings when people use a library, but nobody sees them in a tool that is only used as a command.

| Part | What goes |
| --- | --- |
| `sections` | Sections such as `Args`, `Returns` and `Raises`, in Google, NumPy and Sphinx style |
| `doctests` | Examples that start with `>>>`, with their output, and the title above if nothing else is left under it |
| `details` | Everything after the first paragraph |
| `all` | The whole docstring |

=== "sections"

    ```python
    --8<-- "tests/usage/code/docstrings-sections.txt"
    ```

=== "doctests"

    ```python
    --8<-- "tests/usage/code/docstrings-doctests.txt"
    ```

=== "details"

    ```python
    --8<-- "tests/usage/code/docstrings-details.txt"
    ```

=== "all"

    ```python
    --8<-- "tests/usage/code/docstrings-all.txt"
    ```

And in slimify itself:

{% for value in docstrings -%}
=== "{{ value }}"

    {{ change_itself(docstrings=value) | indent(4) }}

{% endfor %}

Your documentation site is built from the repository, so it stays complete.

### Choose whose docstrings

Put a scope and a colon in front of a part to remove it from some docstrings only. With `--docstrings private:all`, public docstrings stay:

```python
--8<-- "tests/usage/code/docstrings-private.txt"
```

In slimify itself, that changes functions such as this one:

{{ change_itself(docstrings="private:all") }}

These are the scopes:

| Scope | Whose docstrings |
| --- | --- |
| `modules`, `classes`, `functions`, `methods` | Everything of that kind |
| `public`, `private` | Everything that users of your package can or can't see |
| `magic`, or `magic-methods` | Methods such as `__init__` and `__len__` |
| `init-modules` | `__init__.py` files |
| `public-modules`, `public-classes`, `public-functions`, `public-methods` | Public items of one kind |
| `private-modules`, `private-classes`, `private-functions`, `private-methods` | Private items of one kind |

You can combine as many as you like, and each one adds to the others:

| `--docstrings` | What goes |
| --- | --- |
| `init-modules:all,private-modules:all` | The docstrings of `__init__.py` files and private modules |
| `sections,magic:all` | Sections everywhere, and all of the docstrings of magic methods |
| `private:details,public:doctests` | All but the first paragraph of private docstrings, and the doctests in public ones |

Private are names that start with an underscore, everything inside a private class, and functions inside functions. Magic methods are public, unless their class is private. A module is private when its own name or that of a directory above it starts with an underscore. This is about the docstring at the top of the module: what is in it goes by its own name, because it is often imported somewhere public.

### What always stays

Some docstrings always stay, because people see them:

- those of functions with a `command`, `group` or `callback` decorator, which Click and Typer show as help
- the docstring of a module that uses its own `__doc__`, for example as the description of a command

If other code reads docstrings while running, slimify says so. Compare the wheels in that case, or slim with `--verify`:

```console
--8<-- "tests/usage/verify.console"
```

## Settings for some files

To protect one file, [a comment in that file](#protect-code) is enough. For several files, or to remove more from some of them, use the settings.

Some files need something else than the rest. Maybe people read the comments in one module, or nobody sees the docstrings of another. Add `overrides` to your [settings file](../reference/configuration.md#in-a-file):

=== "slimify.toml"

    ```toml
    --8<-- "tests/usage/overrides/slimify.toml"
    ```

=== "pyproject.toml"

    ```toml
    --8<-- "tests/usage/overrides/pyproject.toml"
    ```

Here all comments go, except for those in `greetings/core.py`. The docstrings go from `greetings/cli.py`, and from files and directories in `greetings` that start with an underscore.

- `files` takes one pattern or a list. They work like [those of `--keep`](#choose-files-yourself), with the same warning if one matches nothing.
- `comments` and `docstrings` take the same values as the general settings, and replace those for these files. Use `none` to leave them all in. What you leave out follows the general setting.
- `forbid-comments` works here too. If you [forbid comments](privacy.md#let-slimify-guard-it) and let a module keep them, set it to `none` for that module, or `slimify check` fails.
- If several overrides set the same thing for a file, the last one wins. So put the exceptions below the rule.
- Overrides also count when you use options such as `--comments`, because those only replace the general settings.
- A file that `keep` matches never changes, also when an override matches it.

## Protect code

A comment in the code itself can also tell slimify what to leave alone. Then the reason is next to the code, and it moves along when you rename the file.

| Comment | What stays |
| --- | --- |
| `# slimify: keep` | The comments on that line. Behind a docstring, or on the line with `def` or `class`, the docstring too |
| `# slimify: keep-comments` | All comments in the file |
| `# slimify: keep-docstrings` | All docstrings in the file |
| `# slimify: skip-file` | The whole file, as it is |

The last three work anywhere in a file, but are easiest to find at the top. All of them can follow another comment, as in `# noqa  # slimify: keep`, and you can put a reason behind them, as in `# slimify: keep, our tests read this`.

These comments always win over the settings. Slimify never removes them, so slimming a wheel again doesn't remove more.

## On slimify itself

This is what is left of slimify's own wheel without comments and docstrings:

{{ run_on_itself("slimify slim dist/*.whl -o slimmed --comments all --docstrings all") }}

[Choose your settings](profiles.md#on-slimify-itself) shows what each choice saves.

## When to slim

Slim a wheel after all other steps that change it, such as `auditwheel`, and before you sign or upload it. Slimify refuses wheels with a signature inside, because changing them would break it.
