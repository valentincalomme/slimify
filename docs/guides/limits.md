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

`slimify check` fails when a wheel is over the limit, and shows what takes the space. It also fails when a wheel holds unnecessary files.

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

When a wheel has to grow, raise the limit in the same change. That way it is a decision that someone can review.

The exit code is 0 when all is well, 1 when a wheel fails, and 2 when something else is wrong, such as a file that can't be read.

## In GitHub Actions

The action checks the wheels that you built. It also writes what they are made of to the summary of the run.

```yaml
- run: uv build
- uses: valentincalomme/slimify@v0.1.0rc2
```

It reads the settings of your project. These inputs are optional:

| Input | Meaning |
| --- | --- |
| `wheels` | The wheels to check, `dist/*.whl` by default |
| `max-size` | The largest size allowed, instead of the one in your settings |
| `max-total-size` | The same for the wheel and its dependencies together, counted for Python 3.13 on the system of the job |
| `forbid-comments` | Comments that the wheels may not hold, see [Keep internal notes private](privacy.md#let-slimify-guard-it) |

## Before you push

There is a hook for [prek](https://prek.j178.dev) and [pre-commit](https://pre-commit.com). It builds the wheel and checks it before each push, because building takes too long for every commit.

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
