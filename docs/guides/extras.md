# Make parts optional

The smallest code is the code that someone doesn't download. If only some people need a part of your package, make it an extra. Everyone else gets a smaller package, and whoever needs the part asks for it by name, as in `pip install 'shelf[charts]'`.

## Is it worth it?

It depends on what becomes optional. Dependencies are often much larger than the package itself:

| Package | Without the extra | With the extra |
| --- | ---: | ---: |
| `uvicorn[standard]` | 253.3 kB | 7.1 MB |
| `fastapi[standard]` | 3.4 MB | 17.3 MB |
| `fsspec[s3]` | 221.7 kB | 21.8 MB |

We measured this with `slimify inspect --dependencies` in January 2027, for Python 3.13 on Linux. Sizes are of the download, with all dependencies.

Your own code can be an extra too, but only as a package of its own, because a wheel is always installed as a whole. That rarely saves as much. In slimify, `slimify history` is the largest part that nothing else needs, and it is less than 8% of the wheel.

| What few people need | Advice |
| --- | --- |
| A dependency | Make it an extra. It costs a few lines. |
| A megabyte or more of your own data or compiled code | Consider a package of its own. |
| Some Python modules of your own | Keep them in the package, but [apart from the rest](#keep-parts-separate-from-the-start). |

To see what each dependency adds to your package, [count the dependencies too](makeup.md#count-the-dependencies-too).

### Don't count on faster downloads

More wheels can be downloaded at the same time, but that only helps if they are large:

- pip downloads wheels one after the other. We checked version 26.3.
- uv downloads [up to 50 at once](https://docs.astral.sh/uv/reference/environment/#uv_concurrent_downloads), but it only finds out about an extra after it has read the metadata of your package.
- Each package needs requests of its own, which takes longer than downloading a few kilobytes.

## Keep parts separate from the start

You don't have to split anything now to be able to do it later. Splitting is easy if a part was never mixed with the rest:

- **Give it modules of its own.** Import a dependency only there, for example everything that reads YAML.
- **Let it use the rest, and not the other way around.** Only the place where people ask for the feature, such as a command, imports it.
- **Make a dependency an extra before the first release that needs it.** Afterwards, people who upgrade can lose a feature.

Slimify works like this itself: it is one package, and [a check](../contributing/decisions.md#one-package-with-parts-that-could-be-split-off) keeps the features that could leave apart.

## Make a dependency optional

List it under a name of your choice, such as `web` here:

```toml title="pyproject.toml" hl_lines="10 11"
--8<-- "tests/usage/extras/library.toml"
```

Import it only where you need it. If it isn't there, say how to get it, as the function [below](#make-your-own-code-optional) does for `charts`.

Nobody gets an extra without asking for it. If your package needed the dependency before, people who upgrade lose it, so mention that in your changelog.

## Make your own code optional

The extra `charts` above is a second package. A [workspace of uv](https://docs.astral.sh/uv/concepts/projects/workspaces/) keeps both in one repository, with one `uv.lock`:

```text
pyproject.toml
src/shelf/
packages/shelf-charts/pyproject.toml
packages/shelf-charts/src/shelf_charts/
```

The second package has its own `pyproject.toml`:

```toml title="packages/shelf-charts/pyproject.toml"
--8<-- "tests/usage/extras/charts.toml"
```

The function that needs it explains what to do when it isn't installed:

```python title="src/shelf/reports.py"
--8<-- "tests/usage/extras/reports.txt"
```

Build both packages with one command:

```bash
uv build --all-packages --wheel --out-dir dist
```

### Keep the versions together

If the packages use each other's private code, give them the same version and ask for exactly that one, as `==` does above. uv doesn't compare these versions inside a workspace, so `uv lock` and `uv build` also succeed when you forget one. Install the extra from the wheels that you built, before you publish them:

```bash
uv pip install --no-index --find-links dist --target try-out 'shelf[charts]'
```

This fails if the versions don't fit together. `--no-index` keeps uv away from PyPI. If your packages have other dependencies, leave it out, and ask for the new version, as in `shelf[charts]==1.4.0`.

### What it costs

- **Each package is another project on PyPI**, with a name that you can't easily take back, and its own permission to publish.
- **People have to know about it.** They find out when something is missing.
- **It can turn out not to be worth it.** FastAPI and Typer each had a second, slim package, and [both](https://github.com/fastapi/fastapi/pull/14957) [stopped](https://github.com/fastapi/typer/pull/1568) in February 2026. FastAPI kept the extra for its dependencies.
