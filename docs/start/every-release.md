# Tutorial: slim every release

In this tutorial you let GitHub Actions make each wheel smaller, check it, and publish it. You do the setup once. After that, no one has to think of it.

You need a project on GitHub that you can build with `uv build`, and that publishes to PyPI. [Any build backend](../guides/backends.md) will do. If slimify is new to you, start with [your first small wheel](first-wheel.md).

## Choose what to remove

Put your settings in `pyproject.toml`. Your computer and GitHub then use the same ones. Start with only a limit, a little above the size of your wheel:

```toml title="pyproject.toml"
[tool.slimify]
max-size = "500kB"
```

By default, slimify removes unnecessary files and leaves your code alone. [Choose your settings](../guides/profiles.md) helps you to decide whether to go further.

## Check each pull request

This workflow builds the wheel, writes a smaller copy, and tells you if that copy is broken or too large:

```yaml title=".github/workflows/ci.yml"
--8<-- "tests/usage/automate/ci.yml"
```

- The original goes to `built` and the small one to `dist`, so they never get mixed up.
- `uvx` runs slimify without installing it in your project.
- `slimify verify` imports your package, which needs its dependencies. So here `uv run` adds slimify to the environment of your project.
- The last step reads `dist`. It also adds a table to the summary of the run, which shows what the wheel is made of.

Open a pull request with this file, and look at the summary of its run.

## Publish the small wheel

The workflow for a release does the same, and then uploads `dist`:

```yaml title=".github/workflows/release.yml"
--8<-- "tests/usage/automate/release.yml"
```

It starts when you push a tag such as `v1.2.0`. No password is needed if you tell PyPI once that it can [trust this workflow](https://docs.pypi.org/trusted-publishers/), with the environment `pypi`.

- The source distribution goes to `dist` unchanged. Slimify only changes wheels, and the source should have your tests. If your repository is private, read [what the source distribution gives away](../guides/privacy.md#the-other-ways-out) first.
- Slimming is the last change to the wheel. Tools such as `auditwheel` come before it. Signing comes after it.
- If a step fails, nothing is published.

!!! tip "Try it without publishing"

    Leave out the last step the first time, push a tag, and look at what the other steps print. A version on PyPI can't be replaced.

## Run your tests against the small wheel

Importing every module shows a lot, but not everything. If slimify also removes docstrings, run your tests against the wheel that people will get. Your tests have to be outside of the package for this, or the wheel doesn't have them. Add this step before publishing:

```yaml
- name: Test the smaller copy
  run: uv run --isolated --no-project --with dist/*.whl --with pytest pytest tests
```

If a test fails, [`slimify diagnose`](../guides/diagnose.md) finds out which docstring it needs.

## Where to go from here

- [Limit the size](../guides/limits.md) has all inputs of the action, a limit that includes dependencies, and a hook that checks before you push.
- [Make a badge](../guides/badge.md) shows in your README how large your wheel is, and how much smaller slimify made it.
