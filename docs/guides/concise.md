# Write less code

Slimify makes a wheel smaller without touching what the code does. This page is about the code itself: constructs that are longer than they need to be, code that nobody uses, and tools that find both.

## What it is worth

Dead code is worth removing, because everyone downloads it and nobody runs it. Shorter constructs hardly change the size of a wheel, because wheels are compressed and repeated patterns compress well. Write them for the people who read the code.

This is what we measured in December 2026, with Ruff 0.16.9, in one wheel of each of the 100 most downloaded packages on PyPI, leaving test files out:

| Change | Median saving | Largest saving |
| --- | --- | --- |
| Ruff's fixes for longer constructs, unused imports and unused variables | 0.04% | 4.9% (six) |
| Without branches for other versions than Python 3.13 | 0% | 15.8% (typing-extensions) |
| Without branches for other systems than Linux | 0% | 6.7% (filelock) |

These are estimates of the size only. The changed packages were not tested. The last two rows show what is there, not what can go: [most of these wheels need those branches](#code-for-other-versions-and-systems).

## Let Ruff shorten your code

[Ruff](https://docs.astral.sh/ruff/) finds long constructs and rewrites many of them. Add these [groups of rules](https://docs.astral.sh/ruff/rules/) to its configuration:

```toml
--8<-- "tests/usage/concise/pyproject.toml"
```

The value of `requires-python` matters: Ruff only suggests syntax that your oldest supported Python understands. The last two tables are for [mypy and Vulture](#find-dead-code).

Commit your work first, then run:

```console
--8<-- "tests/usage/concise/fix.console"
```

Ruff calls a fix unsafe when it could change what the code does or drop a comment. Most fixes below are of that kind, so read the changes and run your tests. To see the changes without making them, use `ruff check --diff --unsafe-fixes`. Without `--unsafe-fixes`, Ruff only reports these places.

Ruff made all the changes in the next three examples.

### Conditions

=== "Before"

    ```python
    --8<-- "tests/usage/concise/conditions.before.txt"
    ```

=== "After"

    ```python
    --8<-- "tests/usage/concise/conditions.after.txt"
    ```

### Collections

=== "Before"

    ```python
    --8<-- "tests/usage/concise/collections.before.txt"
    ```

=== "After"

    ```python
    --8<-- "tests/usage/concise/collections.after.txt"
    ```

### Syntax from older versions of Python

=== "Before"

    ```python
    --8<-- "tests/usage/concise/syntax.before.txt"
    ```

=== "After"

    ```python
    --8<-- "tests/usage/concise/syntax.after.txt"
    ```

## Changes to make yourself

Some changes need a person. Ruff reports the loop in `long_titles`, but it doesn't suggest the dataclass or the `Counter`.

=== "Before"

    ```python
    --8<-- "tests/usage/concise/by_hand.before.txt"
    ```

=== "After"

    ```python
    --8<-- "tests/usage/concise/by_hand.after.txt"
    ```

Shorter is not always better. Keep the longer version when it is easier to read, for example instead of a comprehension with several conditions.

## Find dead code

Ruff looks at one file at a time. With the configuration above it finds unused imports (`F401`), unused variables (`F841`) and code that was commented out (`ERA001`). Two other tools find what Ruff misses: mypy finds code that can't run, and Vulture finds private code that nobody uses. The output below is from mypy 2.5 and Vulture 2.16.

### Code that can't run

If you use [mypy](https://mypy.readthedocs.io/) already, it can also find dead code. It knows the types, so it notices conditions that can never be true:

```python
def days_late(days: int) -> int:
    if days is None:
        return 0
    return max(days - 14, 0)
```

```console
$ mypy
src/loans.py:3: error: Statement is unreachable  [unreachable]
Found 1 error in 1 file (checked 1 source file)
```

This needs `warn_unreachable`, which is [not part of `--strict`](https://mypy.readthedocs.io/en/stable/command_line.html#cmdoption-mypy-warn-unreachable). With `check_untyped_defs`, mypy also looks inside functions without type hints.

Mypy trusts the hints. If people without a type checker call your function, they can still pass `None`, so decide whether the check protects them before you remove it. Mypy doesn't report branches for other versions of Python or other systems, nor lines that only raise an error.

### Private code that nobody uses

A public function or method that your own code never calls is not necessarily dead. The people who use your library may call it, or override it if your library is a framework. A name that starts with an underscore is different: by convention, only your own code uses it. If your code doesn't, it can probably go.

Mypy doesn't look for unused functions. [Vulture](https://github.com/jendrikseipp/vulture) does, and the `ignore_names` setting above limits it to private names. The pattern `[!_]*` matches every name that doesn't start with an underscore.

Take this module:

```python
class Exporter:
    """Extend this class to do more with each book."""

    def export(self, book, style):
        render = getattr(self, f"_as_{style}")
        return render(book)

    def export_all(self, books, style):
        return [self.export(book, style) for book in books]

    def _as_text(self, book):
        return f"{book.title} by {book.author}"

    def _old_label(self, book):
        return book.title + ", " + book.author
```

Vulture says nothing about `export_all`, which is public, and reports two private methods:

```console
$ vulture
src/library.py:11: unused method '_as_text' (60% confidence)
src/library.py:14: unused method '_old_label' (60% confidence)
```

The 60% means that Vulture only knows that the name appears nowhere else, so check each one. Here `_old_label` can go, but `_as_text` is called through `getattr`. List such names in a file:

```python title="whitelist.py"
from library import Exporter

Exporter._as_text  # called through getattr
```

Pass that file along, and the name is no longer reported:

```console
$ vulture src whitelist.py
src/library.py:14: unused method '_old_label' (60% confidence)
```

Some advice:

- Check only the source, not the tests. Otherwise a method that only its own test uses looks alive.
- Some private methods are meant to be overridden, or are used by others anyway. Search for the name in the packages that build on yours, if you know them.
- Run Vulture again after removing code, because that can leave more code unused.
- Vulture's exit code is 3 when it finds something, so it can fail a build.
- In an application that nobody imports, public names can be dead too. Leave out `ignore_names` there.

Whole files can be dead weight too. [`slimify inspect`](../start/first-wheel.md#look-inside) lists the ones that a wheel can do without.

## Code for other versions and systems

Code often has branches for older versions of Python. Once you no longer support those versions, the branches are dead. Raise `requires-python`, and the same Ruff commands remove them:

=== "Before"

    ```python
    --8<-- "tests/usage/concise/versions.before.txt"
    ```

=== "After"

    ```python
    --8<-- "tests/usage/concise/versions.after.txt"
    ```

Dependencies can be limited in the same way. With `tomli; python_version < "3.11"`, only the people who need the backport download it.

As long as you support several versions, your source needs every branch. Whether a wheel does depends on its name:

| Name of the wheel ends in | Runs on | Branches it needs |
| --- | --- | --- |
| `py3-none-any.whl` | every Python 3 that `requires-python` allows, on every system | all of them |
| `cp313-cp313-win_amd64.whl` | CPython 3.13 on Windows | only those for that version and system |

In a wheel of the second kind, a branch for Python 3.11 or for Linux never runs. Slimify removes such branches [by itself](slimming.md#code-that-goes-by-itself).

In our measurement those wheels had little to gain. Of the 100 wheels, 28 were made for a specific system, and these branches were at most 0.3% of their size. The large savings in the first table are all in `py3-none-any` wheels, which need every branch.

### Publish a wheel for each version or system

Some packages with a `py3-none-any` wheel could be smaller if they had several wheels. `slimify inspect` tells you if one of them would be at least 1% smaller, and `--all` shows smaller savings too. Here, a module has a different way to play a sound on each system. The same wheel with the name for Windows gets smaller:

```console
--8<-- "tests/usage/narrower.console"
```

The sizes are estimates, one for each system and one for the version of Python that runs slimify. Code that this wheel can lose anyway doesn't count.

To publish such wheels, change the name of the one that you have with [`wheel tags`](https://wheel.readthedocs.io/en/stable/reference/wheel_tags.html), and slim the result:

```bash
uvx wheel tags --python-tag cp313 dist/greetings-1.0-py3-none-any.whl
uvx wheel tags --platform-tag win_amd64 dist/greetings-1.0-py3-none-any.whl
slimify slim dist/*.whl -o slimmed
```

- **Publish the `py3-none-any` wheel too.** Installers take the wheel that fits best, and everyone else gets this one.
- **Use `cp313`, not `py313`.** A `py313` wheel is also for later versions, so it has to keep the code for those.
- **A system wins over a version.** On Python 3.13 for Windows, pip and uv take `py3-none-win_amd64` before `cp313-none-any`.
- **More wheels are more work.** Each one is another file to build, test and upload, for every release. We slimmed typing-extensions 4.16.0 like this in January 2027, and its wheel for Python 3.13 got 14.7% smaller. For filelock 4.7.0 on Windows that was 2.6%. Most packages have far less to gain.

## Code that few people need

Some code is used, but only by a few of the people who download it. You can let them ask for it, and leave it out for everyone else. [Make parts optional](extras.md) shows how, and when that is worth it.
