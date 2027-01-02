# Slimify

<img src="https://valentincalomme.github.io/slimify/dev/assets/logo.png" alt="Logo of slimify: a snake that squeezes a package" width="180">

[![Version](https://img.shields.io/github/v/release/valentincalomme/slimify?include_prereleases&label=version)](https://pypi.org/project/slimify/#history)
[![Python versions](https://img.shields.io/python/required-version-toml?tomlFilePath=https%3A%2F%2Fraw.githubusercontent.com%2Fvalentincalomme%2Fslimify%2Fmain%2Fpyproject.toml)](https://github.com/valentincalomme/slimify/blob/main/pyproject.toml)
[![Downloads per month](https://img.shields.io/pypi/dm/slimify)](https://pypistats.org/packages/slimify)
[![Package repositories](https://img.shields.io/repology/repositories/python:slimify?label=package%20repositories)](https://repology.org/project/python:slimify/versions)
[![GitHub stars](https://img.shields.io/github/stars/valentincalomme/slimify?style=flat&label=stars)](https://github.com/valentincalomme/slimify)
[![License: MIT](https://img.shields.io/github/license/valentincalomme/slimify)](https://github.com/valentincalomme/slimify/blob/main/LICENSE)
[![Slimify](https://img.shields.io/endpoint?url=https%3A%2F%2Fvalentincalomme.github.io%2Fslimify%2Fbadge.json)](https://valentincalomme.github.io/slimify/guides/badge/)

[![CI](https://github.com/valentincalomme/slimify/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/valentincalomme/slimify/actions/workflows/ci.yml)
[![Test coverage](https://img.shields.io/badge/dynamic/toml?url=https%3A%2F%2Fraw.githubusercontent.com%2Fvalentincalomme%2Fslimify%2Fmain%2F.config%2Fcoverage.toml&query=%24.report.fail_under&suffix=%25&label=coverage&color=brightgreen)](https://valentincalomme.github.io/slimify/contributing/testing/#coverage)
[![ty](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2Fastral-sh%2Fty%2Fmain%2Fassets%2Fbadge%2Fv0.json)](https://github.com/astral-sh/ty)
[![Ruff](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2Fastral-sh%2Fruff%2Fmain%2Fassets%2Fbadge%2Fv2.json)](https://github.com/astral-sh/ruff)
[![uv](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2Fastral-sh%2Fuv%2Fmain%2Fassets%2Fbadge%2Fv0.json)](https://github.com/astral-sh/uv)
[![Docs: Zensical](https://img.shields.io/badge/docs-Zensical-FFA656?logo=zensical)](https://valentincalomme.github.io/slimify/)

Keep Python wheels tidy and small.

Wheels often hold files that their users never need, such as tests, C sources and development leftovers. Slimify finds them, and writes a smaller wheel without them. If you want to go further, it can also remove comments and parts of docstrings, and you choose which.

That also helps you to share only what you mean to. Tests can show bugs that are still open, and comments can hold notes that were meant for colleagues. [Keep internal notes private](https://valentincalomme.github.io/slimify/guides/privacy/) shows what slimify removes, and what it can't hide.

<!-- --8<-- [start:demo] -->
![A terminal, where slimify inspect lists the tests in a wheel, and slimify slim writes a wheel without them that is 46.3% smaller](https://valentincalomme.github.io/slimify/assets/demo.gif)
<!-- --8<-- [end:demo] -->

## Install

You need Python 3.11 or later. Slimify has no dependencies, and works with every build backend.

```bash
uv tool install slimify
```

## Quick start

Look at what a wheel is made of, and what it could do without:

```console
$ slimify inspect dist/greetings-1.0-py3-none-any.whl
greetings-1.0-py3-none-any.whl (4.9 kB, 5.7 kB installed)

Made of:
     2.2 kB   43.9%  Tests (unnecessary)
     1.3 kB   26.4%  Metadata
      821 B   16.7%  Code
      270 B    5.5%  Other files
      220 B    4.5%  Docstrings
      148 B    3.0%  Comments

Largest files:
     1.7 kB  greetings/tests/names.csv
      687 B  greetings/core.py
      675 B  greetings-1.0.dist-info/RECORD
      348 B  greetings/tests/test_core.py
      325 B  greetings/cli.py

Tests: 3 files, 2.2 kB
     1.7 kB  greetings/tests/names.csv
      348 B  greetings/tests/test_core.py
      132 B  greetings/tests/__init__.py

Without 3 files, the wheel would be about 2.2 kB (43.9%) smaller.

To leave this out of the build, add this to pyproject.toml:

[tool.hatch.build.targets.wheel]
exclude = ["**/greetings/tests"]
```

Then write the smaller wheel:

```console
$ slimify slim dist/*.whl -o slimmed
greetings-1.0-py3-none-any.whl (4.9 kB)

Removed 3 files:
  greetings/tests/names.csv
  greetings/tests/test_core.py
  greetings/tests/__init__.py

Now 2.6 kB, 46.3% smaller.
Written to slimmed/greetings-1.0-py3-none-any.whl
```

Add `--dry-run` instead of `-o slimmed` to see the same report without writing anything.

## See how a package grew

`slimify history` measures the releases of any package on PyPI, and draws a chart. This is joblib, as published and without the files that its users don't need:

```bash
slimify history joblib -o size.svg
```

![A chart with two lines, for the size of joblib's wheels as published and after slimming. The slimmed line stays well below the other](https://valentincalomme.github.io/slimify/assets/size.svg)

[Chart the size of every release](https://valentincalomme.github.io/slimify/guides/history/) explains how to make one for your own README.

## In GitHub Actions

Add one step after the one that builds your wheels. It replaces them with smaller ones, and fails if those don't work, or are larger than the limit that you set:

```yaml
- run: uv build
- uses: valentincalomme/slimify@v0.3.0rc0
  with:
    output: dist
    verify: true
```

[Use the GitHub Action](https://valentincalomme.github.io/slimify/guides/action/) explains every input, and how to only check wheels without changing them.

## Features

- `slimify inspect` shows what a wheel is made of, and lists unnecessary files.
- `slimify slim` writes smaller wheels. By default it removes unnecessary files, and code for other versions of Python or systems if the name of the wheel says where it runs. On request it also removes comments, all of them or only directives such as `noqa` and TODOs, and parts of docstrings, of all docstrings or for example only private ones. It can go further with asserts, type hints and spaces.
- `slimify check` fails when a wheel is larger than the limit you set, or holds unnecessary files, or comments that you forbid. There is a hook for prek and pre-commit.
- The [GitHub Action](https://valentincalomme.github.io/slimify/guides/action/) slims, verifies and checks your wheels in one step.
- With Hatch, [a build hook](https://valentincalomme.github.io/slimify/guides/hatch/) slims every wheel while it is built. Every other build backend works too, with `slimify slim` after the build.
- `slimify compare` shows what made a wheel larger than an older one, for example than your latest release on PyPI.
- `slimify history` [charts the size of every release](https://valentincalomme.github.io/slimify/guides/history/) of a package, as published and after slimming.
- `slimify verify` imports every module of the old and the new wheel, and reports differences. With `--command "pytest"` it runs your tests with both too. `slimify slim --verify` does that before it writes anything.
- `slimify inspect --dependencies` shows how much is downloaded along with a wheel, and because of which dependency.
- `slimify inspect --package rich` looks inside any package from PyPI.
- `slimify diagnose` finds the docstrings and files that a package breaks without, shows which line needs them, and suggests what to change.
- `slimify badge` makes a badge with the size of your wheel, and how much smaller slimify made it.
- `slimify skill` tells [coding agents](https://valentincalomme.github.io/slimify/guides/agents/) how to use slimify, and when to ask you first.
- Settings come from options, environment variables, or a file such as `slimify.toml`, `.config/slimify.toml` or `pyproject.toml`.

## What to expect

<!-- --8<-- [start:savings] -->
These are the savings on wheels from PyPI, measured on 28 December 2026.

| Wheel | Files only (default) | Comments too | Docstring sections too | All docstrings too |
| --- | --- | --- | --- | --- |
| networkx 3.7 | 47.5% | 52.7% | 59.3% | 79.4% |
| jsonschema 4.26.0 | 55.3% | 57.9% | 61.1% | 67.1% |
| numpy 2.6.0 | 12.0% | 12.5% | 13.3% | 15.2% |
| click 8.5.1 | 0% | 14.4% | 22.5% | 47.8% |
| requests 2.34.2 | 0% | 15.2% | 20.7% | 37.7% |
| rich 15.0.0 | 0% | 4.7% | 12.6% | 19.1% |

Changing docstrings is not safe for every package. For example, `import numpy.ma` stops working without them. `slimify verify` finds such problems, and `slimify diagnose` finds the few docstrings that cause them, so that all the others can go. For NumPy, that is 3 of 1,634.
<!-- --8<-- [end:savings] -->

## Documentation

- [Get started](https://valentincalomme.github.io/slimify/start/) with installing slimify and two tutorials.
- [Guides](https://valentincalomme.github.io/slimify/guides/) for what you want to do, such as [choosing settings](https://valentincalomme.github.io/slimify/guides/profiles/) or [limiting the size](https://valentincalomme.github.io/slimify/guides/limits/).
- [Reference](https://valentincalomme.github.io/slimify/reference/) for every command and setting.

This describes the last release. What is new on `main` is in the [documentation of the version in development](https://valentincalomme.github.io/slimify/dev/).

## Contributing

The [documentation for contributors](https://valentincalomme.github.io/slimify/dev/contributing/) takes you through a first change, and explains how slimify is built and why.

## License

[MIT](https://github.com/valentincalomme/slimify/blob/main/LICENSE)
