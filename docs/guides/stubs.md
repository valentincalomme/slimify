# Ship type stubs separately

Type hints help people who write code: their type checker and their editor read them. Most programs run the same without them. So types can be treated as a development dependency, in a package of their own that only developers install.

Several projects do this already. [`pandas-stubs`](https://pypi.org/project/pandas-stubs/) and [`scipy-stubs`](https://pypi.org/project/scipy-stubs/) are separate from the libraries they describe, and [typeshed](https://github.com/python/typeshed) publishes packages such as [`types-requests`](https://pypi.org/project/types-requests/).

This is a suggestion, not something that slimify does for you.

## Is it worth it?

Often not. Look at how your library is typed:

| Your library has | Advice |
| --- | --- |
| Large `.pyi` files | Consider a separate package. Those files leave the wheel completely. |
| Hints in the `.py` files | Keep them there. A separate package saves nothing as long as the hints also stay in the code. Slimify can [remove some of them](slimming.md#parts-of-the-code), but not those of classes. |
| No types | Start with hints in the code. If you can't change the code, publish stubs. |

This is what we measured in December 2026, in one wheel of each of the 100 most downloaded packages on PyPI:

| Part of the wheel | Wheels that have it | Wheels where it is 1% or more | Largest share |
| --- | --- | --- | --- |
| `.pyi` files | 19 | 6 | 21.7% (googleapis-common-protos) |
| Hints in the code | 84 | 42 | 13.4% (fastapi) |

The second row is an estimate, and leaves out hints on the attributes of classes. To see the share of `.pyi` files in your own wheel, look for "Type stubs" in [the report of `slimify inspect`](makeup.md).

A separate package also has a price:

- **Users have to know about it.** Without the stubs, their type checker knows nothing about your library, and their editor may know less.
- **It can fall behind.** Every release of the library may need a release of the stubs.

That is why the [typing guide for libraries](https://typing.python.org/en/latest/guides/libraries.html) prefers hints in the code.

!!! warning "Some code reads its hints while running"

    Dataclasses, Pydantic, FastAPI and Typer use hints to decide what the code does. Stubs can describe such code, but they can't replace the hints in it.

## Generate the stubs

A stub is a `.pyi` file with the names and types of a module, but not the code. Take a library called `shelf`, with this module:

```python title="src/shelf/loans.py"
--8<-- "tests/usage/stubs/loans.txt"
```

[Stubgen](https://mypy.readthedocs.io/en/stable/stubgen.html) comes with mypy. The output on this page is from version 2.5. Install your library in the same environment, then run:

```console
$ stubgen --package shelf --output stubs
Processed 2 modules
Generated files under stubs/shelf/
```

It makes a stub for every module:

```python title="stubs/shelf/loans.pyi"
--8<-- "tests/usage/stubs/loans.pyi.txt"
```

This is a draft. Stubgen copies the hints that exist, and guesses little:

- `Incomplete` means that the type is missing. Here, `self.title: str = title` in the code would fix it.
- `count_late` has no types, because the code has none.

Add missing hints to the code where you can, not to the stubs. Stubgen overwrites its earlier output without asking, so changes in the stubs are lost when you run it again.

These options help in some cases:

| Option | Use it when |
| --- | --- |
| `--include-docstrings` | Editors should show the docstrings from the stubs |
| `--inspect-mode` | Names are created while the module is imported |
| `--no-import` | Importing the library has side effects |

Use a recent version of mypy. We saw version 1.11 write an `__init__` without types for dataclasses, which hides the types of their fields. Version 2.5 doesn't.

Other tools can do more when the code has few hints. [Pyrefly](https://pyrefly.org/en/docs/stubgen/) infers more types from the code, and [MonkeyType](https://monkeytype.readthedocs.io/en/latest/) records the types that it sees while your tests run. The [typing guide for stubs](https://typing.python.org/en/latest/guides/writing_stubs.html) compares them.

## Check the stubs

[Stubtest](https://mypy.readthedocs.io/en/stable/stubtest.html), also part of mypy, imports the library and compares it with the stubs:

```console
$ MYPYPATH=stubs stubtest shelf
Success: no issues found in 2 modules
```

Run it in CI, so that the stubs can't fall behind. This is what it prints after `days` was renamed to `period` in the code only:

```console
$ MYPYPATH=stubs stubtest --concise shelf
shelf.loans.borrow is inconsistent, stub parameter "days" differs from runtime parameter "period"
```

Stubtest compares names, parameters and default values. It can't tell whether a return type is right, and it doesn't complain about missing types.

## Publish two packages

The stubs get their own `pyproject.toml`, next to the generated directory:

```text
pyproject.toml
src/shelf/
stubs/pyproject.toml
stubs/shelf/
```

```toml title="stubs/pyproject.toml"
--8<-- "tests/usage/stubs/pyproject.toml"
```

- In the wheel, the directory has to be called `shelf-stubs`. [Type checkers look for that name](https://typing.python.org/en/latest/spec/distributing.html#stub-only-packages), and prefer it over types in the library itself.
- The last table is for Hatchling. With another backend, only the way to give the directory that name differs.
- Don't call the package `types-shelf`. Names that start with `types-` are for typeshed.
- The dependency tells which versions of the library the stubs describe.

If the library had `.pyi` files or a `py.typed` marker, leave them out of its wheel. This is for Hatchling, and [other backends](backends.md#leave-tests-out-from-the-start) have similar settings:

```toml title="pyproject.toml"
--8<-- "tests/usage/stubs/library.toml"
```

Then build both:

```bash
uv build --out-dir dist
uv build stubs --out-dir dist
```

## Tell your users

Say in your README that the types are in another package, and that it belongs in the development dependencies:

```bash
uv add shelf
uv add --dev shelf-stubs
```

Take a program with a mistake in it:

```python title="app.py"
from datetime import date

from shelf import borrow

borrow(["Emma"], date.today(), days="7")
```

Without the stubs, mypy can't find the mistake:

```console
$ mypy app.py
app.py:3: error: Skipping analyzing "shelf": module is installed, but missing library stubs or py.typed marker  [import-untyped]
app.py:3: note: See https://mypy.readthedocs.io/en/stable/running_mypy.html#missing-imports
Found 1 error in 1 file (checked 1 source file)
```

With the stubs, it does:

```console
$ mypy app.py
app.py:5: error: Argument "days" to "borrow" has incompatible type "str"; expected "int"  [arg-type]
Found 1 error in 1 file (checked 1 source file)
```

## A smaller step: typing dependencies

You can keep the hints in the code and still spare your users a download. Some libraries depend on `typing-extensions` or on a `types-` package only for their hints. Import those for the type checker alone:

```python
--8<-- "tests/usage/stubs/isbn.txt"
```

`TYPE_CHECKING` is false when the code runs, so `typing_extensions` doesn't have to be installed. The first import keeps Python from evaluating the hints. Type checkers know `typing_extensions` without installing it. If your hints use any other package, developers who use your library need that package too, so mention it in your README.

Don't do this when something reads your hints while the program runs, as in the warning above.
