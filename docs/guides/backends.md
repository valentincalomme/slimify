# Use any build backend

Slimify works with every build backend. It reads the finished wheel, and all wheels have the same format. It never looks at the settings of your backend. Only its [suggestions](#leave-tests-out-from-the-start) differ, and you can do without those. For Hatchling there is also [a hook](hatch.md), which runs slimify as part of the build.

In December 2026, we built the same small package with Hatchling, setuptools, uv, Poetry, PDM, Flit, maturin, scikit-build-core and meson-python. Slimify removed the same kinds of files from each wheel, and the slimmed wheels installed and worked. The tests of slimify repeat this for the first six. The other three need a compiler, so we tried those by hand on Linux.

What does differ is what each backend puts in a wheel, and how you change that.

## What ends up in the wheel

All nine put a `tests` directory in the wheel when it is inside the package. They differ in the other files they find there:

| Backend | Other files inside the package |
| --- | --- |
| Hatchling, Poetry, maturin, scikit-build-core | All, except what `.gitignore` lists |
| uv, PDM, Flit | All, also what `.gitignore` lists |
| setuptools | Python files and type information, and data that you declare or that is in `MANIFEST.in` |
| meson-python | What `meson.build` installs |

So with uv, PDM and Flit, look out for files that only exist on your computer, such as `.DS_Store` or a log. Slimify removes the ones that it knows. For others, use [`remove`](slimming.md#choose-files-yourself).

## Leave tests out from the start

You can let slimify remove the tests after each build, or tell your backend to leave them out. The second also makes the build itself tidy, and `slimify check` tells you when something slips through.

`slimify inspect` and `slimify check` suggest the setting when they find unnecessary files. The wheel says which backend built it, and slimify works out the shortest patterns that match those files and nothing else in the wheel:

```console
--8<-- "tests/usage/tidy_build.console"
```

If your `pyproject.toml` already has that table, add the setting to it. In the output of `--json`, it is under `advice`.

These are the settings for a package called `greetings`:

=== "Hatchling"

    ```toml title="pyproject.toml"
    --8<-- "tests/usage/backends/hatchling.toml"
    ```

=== "setuptools"

    ```toml title="pyproject.toml"
    --8<-- "tests/usage/backends/setuptools.toml"
    ```

=== "uv"

    ```toml title="pyproject.toml"
    --8<-- "tests/usage/backends/uv_build.toml"
    ```

=== "Poetry"

    ```toml title="pyproject.toml"
    --8<-- "tests/usage/backends/poetry.toml"
    ```

=== "PDM"

    ```toml title="pyproject.toml"
    --8<-- "tests/usage/backends/pdm.toml"
    ```

=== "Flit"

    ```toml title="pyproject.toml"
    --8<-- "tests/usage/backends/flit.toml"
    ```

The patterns that start with `**/`, and those of uv, work with and without a `src` directory. The example for setuptools is for a package in `src`.

The settings for Poetry, PDM and Flit also leave the tests out of the source distribution (sdist).

Slimify links to this page instead of suggesting a setting when it can't be certain:

- The wheel is from another backend, such as setuptools. Its settings depend on where your package is, and a wheel doesn't tell.
- The files are next to your package instead of in it, such as `tests` at the top of the wheel. One of your settings includes them, so change that one.
- The files are sources of compiled code, and the setting would leave them out of the sdist too. Then nobody could build your package from it.
- A pattern would also match a file that the package uses.

For the others:

- maturin has [`exclude`](https://www.maturin.rs/config), as in `exclude = ["**/tests/**"]`.
- scikit-build-core has [`wheel.exclude`](https://scikit-build-core.readthedocs.io/en/stable/reference/configs.html), as in `wheel.exclude = ["greetings/tests/**"]`.
- meson-python installs what `meson.build` says. If that uses `install_subdir`, add `exclude_directories: ['tests']` there.

## Flit, and other settings for the sdist

Flit can't leave files out of a wheel, only out of the sdist. That still works if you build the wheel from the sdist, which `uv build` and `python -m build` do when you run them without `--wheel`.

`--build` and the [hook](limits.md#before-you-push) build the wheel that way too. So they see what you release: a file that your settings leave out of the sdist isn't in the wheel either, with any backend. The price is that each build starts from a fresh copy, so a package with compiled code is compiled again every time.

If you release with `--wheel`, or with a tool that builds straight from the project, the two can differ. In that case, build first and check the result:

```bash
uv build --wheel
slimify check dist/*.whl
```

## setuptools, and files from an earlier build

setuptools keeps files in `build` and in a directory that ends in `.egg-info`, and uses them again. After you exclude or delete something, it can still end up in the next wheel, also in one from `--build`. Remove both directories after such a change. A fresh checkout, as in CI, doesn't have this problem.

## When to run slimify

Slimify is a step after the build. That is why it works with every backend:

```bash
uv build
slimify slim dist/*.whl --in-place
```

The sdist stays as it is. When someone installs from the sdist, their computer builds the wheel, and slimify isn't part of that.

With Hatchling, you can [make it a part of the build](hatch.md) instead.
