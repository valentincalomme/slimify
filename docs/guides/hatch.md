# Slim while Hatch builds

If your project builds with Hatchling, the build backend of [Hatch](https://hatch.pypa.io), slimify can be a part of the build. Every wheel is then small from the start, also when you build by hand, and nobody can forget the second step. With another backend, [run slimify after the build](backends.md#when-to-run-slimify).

## Turn it on

Add a table for the hook to your `pyproject.toml`:

```toml title="pyproject.toml" hl_lines="9 10"
--8<-- "tests/usage/hatch/pyproject.toml"
```

`dependencies` tells Hatchling to get slimify before it builds a wheel. You don't have to install slimify yourself, or add it to `requires`.

Now build as you always do, with `uv build`, `python -m build` or `hatch build`. The wheel in `dist` is the slimmed one, and the build shows the same report as [`slimify slim`](slimming.md). pip only shows it if you add `--verbose`.

- **Settings** come from the [usual places](../reference/configuration.md), such as `[tool.slimify]`. The table of the hook only takes the options that Hatch has for every hook. A setting for slimify in there stops the build, because it would do nothing.
- **If something is wrong**, such as a mistake in the settings, the build fails and leaves no wheel behind. Set `SLIMIFY_VERBOSE=1` to [see what slimify did](problems.md#see-what-slimify-did).
- **Other hooks** that change the finished wheel have to come first. Hatch runs hooks in the order of your file, and those for all targets before those for the wheel.

The source distribution (sdist) keeps your tests, and editable installations stay as they are.

## Compare it with the original

The original is gone after the build. To [compare the two](verify.md), build it once more without hooks:

```bash
uv build
HATCH_BUILD_NO_HOOKS=true uv build --wheel --out-dir original
slimify verify original/*.whl dist/*.whl
```

This turns off all hooks. If your package needs another one, such as a hook that writes the version to a file, use `enable-by-default` instead, as below. Then a build without the variable gives you the original.

## When others build your package

Someone who installs your package from the sdist builds the wheel on their own computer. The hook runs there too, so slimify is downloaded first, and that build fails if it can't be. Most people get the wheel from PyPI and never notice.

If your package is often built from source, for example by Linux distributions, only turn the hook on for your own builds:

```toml
[tool.hatch.build.targets.wheel.hooks.slimify]
dependencies = ["slimify >= 0.1.0rc3"]
enable-by-default = false
```

Hatchling then skips the hook, and doesn't download slimify, unless you set a variable:

```bash
HATCH_BUILD_HOOK_ENABLE_SLIMIFY=true uv build
```

The price is that you can forget it again, so set it in the workflow that publishes your package.

## Together with the rest of slimify

- [`slimify check --build`](limits.md#without-a-hook) and the hook for prek and pre-commit build with Hatchling too, so they check the slimmed wheel.
- [The GitHub Action](action.md) is still useful to verify the wheel and to check its size. It finds nothing more to remove, because slimming twice [changes nothing](safety.md#the-same-result-every-time).
- Tools that change the wheel later, such as `auditwheel`, should [come before slimify](slimming.md#when-to-slim). If you use one, leave out the hook, and slim after that tool.
