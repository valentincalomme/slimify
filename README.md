# Slimify

[![Version](https://img.shields.io/github/v/release/valentincalomme/slimify?include_prereleases&label=version)](https://pypi.org/project/slimify/#history)
[![Python versions](https://img.shields.io/python/required-version-toml?tomlFilePath=https%3A%2F%2Fraw.githubusercontent.com%2Fvalentincalomme%2Fslimify%2Fmain%2Fpyproject.toml)](https://github.com/valentincalomme/slimify/blob/main/pyproject.toml)
[![Downloads per month](https://img.shields.io/pypi/dm/slimify)](https://pypistats.org/packages/slimify)
[![License: MIT](https://img.shields.io/github/license/valentincalomme/slimify)](https://github.com/valentincalomme/slimify/blob/main/LICENSE)
[![Slimify](https://img.shields.io/endpoint?url=https%3A%2F%2Fvalentincalomme.github.io%2Fslimify%2Fbadge.json)](https://valentincalomme.github.io/slimify/badge/)

[![CI](https://github.com/valentincalomme/slimify/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/valentincalomme/slimify/actions/workflows/ci.yml)
[![Test coverage](https://img.shields.io/badge/dynamic/toml?url=https%3A%2F%2Fraw.githubusercontent.com%2Fvalentincalomme%2Fslimify%2Fmain%2Fpyproject.toml&query=%24.tool.coverage.report.fail_under&suffix=%25&label=coverage&color=brightgreen)](https://github.com/valentincalomme/slimify/blob/main/CONTRIBUTING.md#tests)
[![ty](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2Fastral-sh%2Fty%2Fmain%2Fassets%2Fbadge%2Fv0.json)](https://github.com/astral-sh/ty)
[![Ruff](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2Fastral-sh%2Fruff%2Fmain%2Fassets%2Fbadge%2Fv2.json)](https://github.com/astral-sh/ruff)
[![uv](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2Fastral-sh%2Fuv%2Fmain%2Fassets%2Fbadge%2Fv0.json)](https://github.com/astral-sh/uv)
[![Docs: Zensical](https://img.shields.io/badge/docs-Zensical-FFA656?logo=zensical)](https://valentincalomme.github.io/slimify/)

Keep Python wheels tidy and small.

Wheels often hold files that their users never need, such as tests, C sources and development leftovers. Slimify finds them, and writes a smaller wheel without them. If you want to go further, it can also remove comments and parts of docstrings, and you choose which.

![A terminal, where slimify inspect lists the tests in a wheel, and slimify slim writes a wheel without them that is 46.3% smaller](https://valentincalomme.github.io/slimify/demo.gif)

## Install

The first release is being tried out, as version 0.1.0rc1. Give that version when you install it, because without it you get an older, empty package. You need Python 3.11 or later. Slimify has no dependencies, and works with every build backend.

```bash
uv tool install slimify==0.1.0rc1
```

## Quick start

Look at what a wheel is made of, and what it could do without:

```console
$ slimify inspect dist/greetings-1.0-py3-none-any.whl
greetings-1.0-py3-none-any.whl (4.9 kB, 5.7 kB installed)

Made of:
     2.2 kB   44.0%  Tests (unnecessary)
     1.3 kB   26.3%  Metadata
      821 B   16.7%  Code
      270 B    5.5%  Other files
      220 B    4.5%  Docstrings
      148 B    3.0%  Comments

Largest files:
     1.7 kB  greetings/tests/names.csv
      687 B  greetings/core.py
      673 B  greetings-1.0.dist-info/RECORD
      348 B  greetings/tests/test_core.py
      325 B  greetings/cli.py

Tests: 3 files, 2.2 kB
     1.7 kB  greetings/tests/names.csv
      348 B  greetings/tests/test_core.py
      132 B  greetings/tests/__init__.py

Without 3 files, the wheel would be about 2.2 kB (44.0%) smaller.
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

## Features

- `slimify inspect` shows what a wheel is made of, and lists unnecessary files.
- `slimify slim` writes smaller wheels. By default it only removes files. On request it also removes comments, all of them or only directives such as `noqa` and TODOs, and parts of docstrings, of all docstrings or for example only private ones.
- `slimify check` fails when a wheel is larger than the limit you set, or holds unnecessary files. There is a GitHub Action, and a hook for prek and pre-commit.
- `slimify verify` imports every module of the old and the new wheel, and reports differences.
- `slimify inspect --dependencies` shows how much is downloaded along with a wheel, and because of which dependency.
- `slimify inspect --package rich` looks inside any package from PyPI.
- `slimify diagnose` finds the docstrings and files that a package breaks without, shows which line needs them, and suggests what to change.
- `slimify badge` makes a badge that shows how much smaller your wheel is.
- Settings come from options, environment variables, `slimify.toml`, `.slimify.toml` or `pyproject.toml`.

## What to expect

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

## Documentation

Start with the tutorials:

- [Your first small wheel](https://valentincalomme.github.io/slimify/tutorial/)
- [Slim every release](https://valentincalomme.github.io/slimify/automate/)

Look up how to do something:

- [Choose your settings](https://valentincalomme.github.io/slimify/profiles/)
- [See what a wheel is made of](https://valentincalomme.github.io/slimify/makeup/)
- [Slim a wheel](https://valentincalomme.github.io/slimify/slimming/)
- [Use any build backend](https://valentincalomme.github.io/slimify/backends/)
- [Limit the size](https://valentincalomme.github.io/slimify/limits/)
- [Compare two wheels](https://valentincalomme.github.io/slimify/verify/)
- [Find what a package needs](https://valentincalomme.github.io/slimify/diagnose/)
- [Make a badge](https://valentincalomme.github.io/slimify/badge/)
- [Solve problems](https://valentincalomme.github.io/slimify/problems/)

Look up the details:

- [Configuration](https://valentincalomme.github.io/slimify/configuration/)
- [Command reference](https://valentincalomme.github.io/slimify/reference/)
- [Use it from Python](https://valentincalomme.github.io/slimify/python/)
- [How it stays safe](https://valentincalomme.github.io/slimify/safety/)

## Contributing

The [documentation for contributors](https://valentincalomme.github.io/slimify/contributing/) takes you through a first change, and explains how slimify is built and why. [CONTRIBUTING.md](https://github.com/valentincalomme/slimify/blob/main/CONTRIBUTING.md) has the commands and rules.

## License

[MIT](https://github.com/valentincalomme/slimify/blob/main/LICENSE)
