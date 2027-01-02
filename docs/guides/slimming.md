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

=== "Recording"

    {{ recording("dry_run", "A terminal, where slimify slim --dry-run lists what it would remove, and says that the wheel would be 52.4% smaller") }}

=== "Text"

    ```console
    --8<-- "tests/usage/dry_run.console"
    ```

## Unnecessary files

By default slimify removes these files. `slimify inspect` lists them. Your code stays as it is, except for [what can't run](#code-that-goes-by-itself).

| Category | Examples |
| --- | --- |
| `tests` | `tests/`, `test/`, `conftest.py`, and `test_*.py` files that define tests |
| `docs` | `docs/`, `examples/`, `benchmarks/`, `README.md` |
| `sources` | `.c`, `.cpp`, `.pyx` and similar, but not headers or `.pxd` files |
| `bytecode` | `__pycache__/`, and `.pyc` files next to their `.py` file |
| `leftovers` | `.gitignore`, `.DS_Store`, and files for the build such as `pyproject.toml`, `setup.py` and `Cargo.toml` |
| `chosen` | files that you asked to remove with `--remove` |

[What slimify recognizes](../reference/recognized.md#files) has every name.

A name alone can mislead: `django.test` is part of Django's public API. So slimify reads the code with `ast`, follows the imports from the rest of the package and from its entry points, and leaves the files it reaches alone. It also leaves most files alone whose name appears in a string in the code, because the package may open them.

### Instructions for coding agents

Some packages ship an [Agent Skill](https://agentskills.io), such as `greetings/.agents/skills/greetings/SKILL.md`. Slimify leaves the directory of a skill alone, also if it holds examples or a `README.md`, because agents read those. A skill in a directory that goes, such as `tests`, goes too.

If you don't want to ship a skill, name it with `--remove "greetings/.agents"`.

## Choose files yourself

Other packages may use your tests, and slimify can't see that. Use `--keep` for files that have to stay, and `--remove` for files that can go too. Both can be repeated, and `--keep` wins.

```console
--8<-- "tests/usage/keep.console"
```

A pattern is compared with the path once installed, such as `greetings/tests/data.csv`. A `*` matches any text, slashes included, `?` matches one character, and `[ab]` one of those. Capitals count. The name of a directory covers everything in it. Put patterns between quotes, or your shell may fill them in.

A pattern that matches nothing is often a typing mistake, so slimify warns about it:

```console
--8<-- "tests/usage/unmatched.console"
```

It is only a warning, because a pattern can be right for one wheel and match nothing in the next. If you give several wheels, slimify only names the patterns that match in none of them. `slimify check` doesn't warn about `--remove`, because those files are gone once a wheel is slimmed. Metadata and scripts never match, because slimify leaves those alone.

Files that you keep are not changed either. To leave out only the comments of a file, or only its docstrings, [give it settings of its own](#settings-for-some-files).

## Code

Comments, docstrings and [parts of the code itself](#parts-of-the-code) only go if you ask for it, and you choose which ones. The examples for comments and docstrings start from this module:

```python
--8<-- "tests/usage/code/original.txt"
```

Lines are left empty rather than removed, so that line numbers in tracebacks still match your repository. Only [`--code lines`](#parts-of-the-code) changes that.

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

For anything else, use a pattern that starts with `#`. For example, `--comments "todos,# region*"` also removes comments that start with `# region`. It has to match the whole comment, and capitals count.

These always stay:

- licence and copyright notices, wherever they are, which slimify recognizes by [a few words](../reference/recognized.md#licence-notices)
- the `#!` line and the encoding at the top of a file
- comments for type checkers in type stubs (`.pyi` files), such as `# type: ignore`

A TODO or a comment for a tool in the middle of a licence notice does go. A line with only `#` takes its place, so the notice stays in one piece.

From type stubs, slimify only removes comments. Their docstrings and code stay.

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

[What slimify recognizes](../reference/recognized.md#sections-of-docstrings) lists the titles of sections.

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

## Parts of the code

`--code` takes one or more of these, separated by commas. Most of them save little, and some change what your package can do. So read what you give up, and [compare the wheels](verify.md) or run your tests with the slimmed wheel.

| Kind | What goes | What you give up |
| --- | --- | --- |
| `asserts` | Statements with `assert`, as with `python -O` | Mistakes that they catch go on unnoticed |
| `debug-logs` | Calls such as `logger.debug(...)` | Nobody can turn these messages on |
| `other-versions` | Code for versions of Python that the wheel can't be installed on | Nothing. [Often automatic](#code-that-goes-by-itself) |
| `other-systems` | Code for operating systems that the wheel can't be installed on | Nothing. [Often automatic](#code-that-goes-by-itself) |
| `type-checking` | Code behind `if TYPE_CHECKING` | Type checkers know less about your package |
| `local-hints` | Type hints of variables in functions | Nothing, because Python never looks at them |
| `function-hints` | Type hints of parameters and results | Editors and type checkers know less. Code that reads hints while running can break |
| `spaces` | Indentation, down to one space for each level, and spaces between words and signs | The installed code is harder to read |
| `lines` | Empty lines, and line breaks between brackets | Line numbers in tracebacks no longer match your repository |

There is no `all`, because these differ too much. If nobody reads the installed code, `other-versions,local-hints,spaces` is a good start: the package does the same, and tracebacks keep their line numbers.

The examples start from this module, in a wheel for Python 3.13 on Linux called `demo-1.0-cp313-cp313-manylinux_2_28_x86_64.whl`:

```python
--8<-- "tests/usage/code/program.txt"
```

=== "asserts"

    ```python
    --8<-- "tests/usage/code/code-asserts.txt"
    ```

=== "debug-logs"

    ```python
    --8<-- "tests/usage/code/code-debug-logs.txt"
    ```

=== "other-versions"

    ```python
    --8<-- "tests/usage/code/code-other-versions.txt"
    ```

=== "other-systems"

    ```python
    --8<-- "tests/usage/code/code-other-systems.txt"
    ```

=== "type-checking"

    ```python
    --8<-- "tests/usage/code/code-type-checking.txt"
    ```

=== "local-hints"

    ```python
    --8<-- "tests/usage/code/code-local-hints.txt"
    ```

=== "function-hints"

    ```python
    --8<-- "tests/usage/code/code-function-hints.txt"
    ```

=== "spaces"

    ```python
    --8<-- "tests/usage/code/code-spaces.txt"
    ```

=== "lines"

    ```python
    --8<-- "tests/usage/code/code-lines.txt"
    ```

And in slimify itself:

{% for value in ["local-hints", "function-hints", "spaces"] -%}
=== "{{ value }}"

    {{ change_itself(code=value) | indent(4) }}

{% endfor %}

### Code that goes by itself

The name of a wheel often says where it runs. Then slimify removes code for other places without a setting, because nobody can run it there:

| Name of the wheel ends in | What goes by itself |
| --- | --- |
| `cp313-cp313-win_amd64.whl` | Code for other versions of Python than 3.13, and for other systems than Windows |
| `cp313-none-any.whl` | Code for other versions than 3.13 |
| `py313-none-any.whl`, `cp313-abi3-any.whl` | Code for versions before 3.13, because these also run on later ones |
| `py3-none-win_amd64.whl` | Code for other systems than Windows |
| `py3-none-any.whl` | Nothing. `slimify inspect` tells you [what several wheels would save](concise.md#publish-a-wheel-for-each-version-or-system) |

The other kinds only go if you ask, and come on top of this. Put `none` in the list to switch it off:

- `--code none` leaves all code as it is.
- `--code none,spaces` only removes spaces.
- `--code none,other-versions` leaves out the other systems.

In [settings for some files](#settings-for-some-files), `code` works the same way, also if `none` is in the general setting. In the code itself, [`# slimify: keep-code`](#protect-code) protects one file.

A `py3-none-any` wheel can still have code for versions below the lowest in `Requires-Python`. Ask for `--code other-versions` to remove that, or better, [remove it from your source](concise.md#code-for-other-versions-and-systems). Slimify isn't a tool for finding dead code in general. [mypy and Vulture](concise.md#find-dead-code) are.

### What each kind leaves alone

- **`asserts`** stay in test files, and in directories called `test`, `tests` or `testing`, because a test without them always passes. If you offer helpers for tests elsewhere, protect them with [settings for those files](#settings-for-some-files). An `assert` that gives a name a value stays too.
- **`debug-logs`** go if the logger has a name such as `logger`, `log` or `self._logger`. If the message calls something that could have an effect, as in `logger.debug(queue.pop())`, it stays. Harmless calls such as `len(x)` can go.
- **`other-versions`** looks at the name of the wheel, and at the lowest version in `Requires-Python`. **`other-systems`** only looks at the name. A wheel that ends in `py3-none-any` is for every system, so nothing goes there. Slimify only knows conditions about `sys.version_info`, `sys.platform`, `os.name` and `platform.system()`.
- **`local-hints`** and **`function-hints`** never touch the hints in the body of a class or at the top of a module, because dataclasses, Pydantic and others read those.
- **`function-hints`** also skips functions with a decorator, unless it is a well-known one such as `property` or `staticmethod`. FastAPI, Typer and `functools.singledispatch` read the hints of the functions that they decorate. Without a decorator, slimify can't see that a function is used like that, as in `typer.run(main)` or `Depends(get_user)`.

[What slimify recognizes](../reference/recognized.md#debug-logs) lists the calls, decorators and systems that it knows.

### What each kind saves

This is how much smaller the Python code of 42 popular packages got, after compression:

| Kind | Half of them saved at least | The most |
| --- | --- | --- |
| `asserts` | 0.2% | 0.9% (fastapi) |
| `debug-logs` | 0% | 1.0% (botocore) |
| `other-versions` | 0% | 0.5% (aiohttp) |
| `other-systems` | 0% | 0.3% (tornado) |
| `type-checking` | 0.3% | 2.5% (requests) |
| `local-hints` | 0.2% | 0.8% (fastapi) |
| `function-hints` | 2.2% | 18.8% (fastapi) |
| `spaces` | 3.7% | 5.9% (fastapi) |
| `lines` | 2.3% | 4.8% (sqlalchemy) |

If comments and docstrings go too, `spaces,lines` saved about 9% of the code that was left.

### What broke

The test suites of ten of these packages ran before and after slimming, in three rounds. In the round with only `lines`, nothing changed. The others showed what the table at the top warns about:

- **`function-hints` broke FastAPI.** It reads the hints of its own functions, so 246 of its 4,960 tests failed. In Pydantic, 9 of 10,898 failed, about the signatures that it makes for models. Nothing changed in the other eight. So don't use this kind for packages that are about hints.
- **`asserts` turned off checks.** FastAPI, Flask and Pydantic use some to tell developers about mistakes, and 27 tests noticed that these were gone.
- **`debug-logs`** made 3 tests fail in packaging and urllib3, which look for such a message.

All modules could still be imported, so `slimify verify` alone doesn't find such problems. [Give it your tests](verify.md#run-your-tests-too) to find them.

Several statements on one line, as tools for JavaScript write them, would make most wheels a little larger. So slimify doesn't do that.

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
- `comments`, `docstrings` and `code` take the same values as the general settings, and replace those for these files. Use `none` to leave them all in. For `code`, [`none` has to come first](#code-that-goes-by-itself) if you want nothing but what you list. What you leave out follows the general setting.
- `forbid-comments` works here too. If you [forbid comments](privacy.md#let-slimify-guard-it) and let a module keep them, set it to `none` for that module, or `slimify check` fails.
- If several overrides set the same thing for a file, the last one wins. So put the exceptions below the rule.
- Overrides also count when you use options such as `--comments`, because those only replace the general settings.
- A file that `keep` matches never changes, also when an override matches it.

## Protect code

A comment in the code itself can also tell slimify what to leave alone. Then the reason is next to the code, and it moves along when you rename the file.

| Comment | What stays |
| --- | --- |
| `# slimify: keep` | The comments and the code on that line. Behind a docstring, or on the line with `def` or `class`, the docstring too |
| `# slimify: keep-code` | All code in the file |
| `# slimify: keep-comments` | All comments in the file |
| `# slimify: keep-docstrings` | All docstrings in the file |
| `# slimify: skip-file` | The whole file, as it is |

The last four work anywhere in a file, but are easiest to find at the top. All of them can follow another comment, as in `# noqa  # slimify: keep`, and you can put a reason behind them, as in `# slimify: keep, our tests read this`.

These comments always win over the settings. Slimify never removes them, so slimming a wheel again doesn't remove more.

## Show the result in GitHub

`--summary FILE` adds a table with the old and new sizes to the end of a file, next to the usual report. In a workflow, that can be the summary of the run:

```bash
slimify slim dist/*.whl -o slimmed --summary "$GITHUB_STEP_SUMMARY"
```

[The GitHub Action](action.md) does this for you.

## On slimify itself

This is what is left of slimify's own wheel without comments and docstrings:

{{ run_on_itself("slimify slim dist/*.whl -o slimmed --comments all --docstrings all") }}

[Choose your settings](profiles.md#on-slimify-itself) shows what each choice saves.

## When to slim

Slim a wheel after all other steps that change it, such as `auditwheel`, and before you sign or upload it. Slimify refuses wheels with a signature inside, because changing them would break it.
