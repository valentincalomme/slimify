---
render_macros: true
---

# Limit the size

Packages grow a little with every change, and nobody notices. Set a limit, and let your tools tell you when a wheel goes over it.

## Set a limit

Look at how large your wheel is now with [`slimify inspect --build`](makeup.md), and choose a limit a little above that:

```toml
[tool.slimify]
max-size = "500kB"
```

`slimify check` fails when a wheel is over the limit, and shows what takes the space. It also fails when a wheel holds unnecessary files, and suggests [how to leave them out of the build](backends.md#leave-tests-out-from-the-start).

```console
--8<-- "tests/usage/check.console"
```

This is slimify's own wheel, with a limit that is far too low:

{{ run_on_itself("slimify check dist/*.whl --max-size 10kB") }}

## Limit the total with dependencies

`max-total-size` is a limit for the wheel and everything that gets installed with it:

```console
--8<-- "tests/usage/total.console"
```

You can leave out dependencies that you accept as they are, or count only some:

```toml
[tool.slimify]
max-total-size = "2MB"
exclude-dependencies = ["tables"]
```

- `exclude-dependencies` leaves out these packages, and what only they need.
- `include-dependencies` counts only these packages, and everything that they need. What you exclude still doesn't count.

The total can change without a change of yours, because it uses the newest versions that fit together. It also differs between systems and versions of Python, see [Count the dependencies too](makeup.md#count-the-dependencies-too). `--extras NAMES` adds the dependencies of extras.

## Raise a limit

When a wheel has to grow, raise the limit in the same change. That way it is a decision that someone can review. [`slimify compare`](growth.md) shows what made it grow.

The exit code is 0 when all is well, 1 when a wheel fails, and 2 when something else is wrong, such as a file that can't be read.

## In GitHub Actions

[The action](action.md) fails when a wheel that you built is over the limit in your settings. It can slim the wheel first.

```yaml
- run: uv build
- uses: valentincalomme/slimify@v0.1.0rc2
```

It counts dependencies for one version of Python, which you can choose, on the system of the job.

## Before you push

There is a hook for [prek](https://prek.j178.dev) and [pre-commit](https://pre-commit.com). It builds the wheel and checks it before each push, because building takes too long for every commit. Like a release, it [builds the source distribution first](backends.md#flit-and-other-settings-for-the-sdist), and the wheel from that.

```yaml
repos:
  - repo: https://github.com/valentincalomme/slimify
    rev: v0.1.0rc2
    hooks:
      - id: slimify-check
```

Install it with `prek install --hook-type pre-push`, or the same with `pre-commit`. The limit comes from your settings, or from `args: [--max-size=500kB]`.

## Without a hook

`slimify check --build` does the same by hand. It needs [build](https://pypi.org/project/build/) next to slimify, or uv.
