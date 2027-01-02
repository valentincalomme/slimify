# Tutorial: your first small wheel

In this tutorial you build a small package, find out what is in its wheel, and make that wheel smaller. You then store your choices in the project. It takes about ten minutes.

You need [uv](https://docs.astral.sh/uv/) and slimify. [Install slimify](index.md) first.

## Make a package

`recipes` changes the amounts in a recipe for more or fewer people. Make an empty directory with these four files in it:

```toml title="pyproject.toml"
--8<-- "tests/usage/tutorial/pyproject.toml"
```

```python title="src/recipes/__init__.py"
--8<-- "tests/usage/tutorial/init.txt"
```

```python title="src/recipes/scaling.py"
--8<-- "tests/usage/tutorial/scaling.txt"
```

```python title="src/recipes/tests/test_scaling.py"
--8<-- "tests/usage/tutorial/test_scaling.txt"
```

Then build the wheel. This is the file that people download when they install the package:

```bash
uv build --wheel
```

## Look inside

```console
--8<-- "tests/usage/tutorial/inspect.console"
```

The first list divides the whole wheel by what is in it. This package is so small that half of it is metadata, which every wheel needs.

One line says "unnecessary". The tests are inside the package, so everyone who installs `recipes` downloads them, and nobody there runs them.

## Make it smaller

`slimify slim` writes a second wheel with the same name to another directory. The first one stays as it was.

```console
--8<-- "tests/usage/tutorial/slim.console"
```

This saves a little more than the estimate. Without the tests, the list of files in the wheel gets shorter too.

## Check that it still works

`slimify verify` imports every module from both wheels, and compares them:

```console
--8<-- "tests/usage/tutorial/verify.console"
```

This package has no dependencies. If yours does, install them in the same environment as slimify, because its modules can't be imported without them.

## Go a step further

So far, your code is the same in both wheels. Slimify can also shorten the code itself, but only when you ask for it. Two things in `scaling.py` are of no use to someone who installs the package:

- `# fmt: skip` is an instruction for a code formatter.
- `Args` and `Returns` repeat what the parameters say, and are mostly there for an API reference.

Try it with a dry run, which writes nothing:

```console
--8<-- "tests/usage/tutorial/dry_run.console"
```

The comment about flour stays, and so does the first line of the docstring, which editors show.

## Store your choices

Options are easy to forget. Add them to `pyproject.toml`, together with a limit for the size:

```toml title="pyproject.toml"
--8<-- "tests/usage/tutorial/settings.toml"
```

Now the short command does the same:

```console
--8<-- "tests/usage/tutorial/settings.console"
```

`slimify check` tells whether a wheel is tidy and within the limit. The original isn't tidy, and the new one is:

```console
--8<-- "tests/usage/tutorial/check.console"
```

For the first wheel, the exit code is 1, so this command can stop a release. Slimify also suggests a setting that [leaves the tests out of the build](../guides/backends.md#leave-tests-out-from-the-start), so that there is nothing to remove next time.

## What you know now

- `inspect` shows what is in a wheel.
- `slim` writes a smaller one. It only removes what nobody can use, unless you ask for more.
- `verify` compares the two.
- `check` guards the result.

Next, [let GitHub do all of this for you](every-release.md), or [choose the settings that fit your own package](../guides/profiles.md).
