# Slimify

Keep Python wheels tidy and small.

Wheels often hold files that their users never need, such as tests, C sources and development leftovers. Everyone who installs the package downloads them. Slimify finds them, and writes a smaller wheel without them.

## Install

Slimify has not been released on PyPI yet. Install it from GitHub, with Python 3.11 or later. It has no dependencies.

```bash
uv tool install git+https://github.com/valentincalomme/slimify
```

## Quick start

Look at what a wheel is made of, and what it could do without. The wheel is not changed.

```console
--8<-- "tests/usage/inspect.console"
```

Then write the smaller wheel, under the same name, to another directory:

```console
--8<-- "tests/usage/slim.console"
```

The new wheel installs like the old one.

## Where to go next

- [See what a wheel is made of](makeup.md) explains the report of `slimify inspect`.
- [Slim a wheel](slimming.md) explains what is removed, and how to go further than files.
- [Configuration](configuration.md) shows how to keep settings in your project.
- [Limit the size](limits.md) stops wheels that are too large, with a GitHub Action or a hook.
- [Compare two wheels](verify.md) finds out whether the smaller one still works.
- [Find what a package needs](diagnose.md) shows which docstrings it breaks without, and what to change.
- [Make a badge](badge.md) shows the world how much you saved.
- [Use it from Python](python.md) is for your own build scripts.
- [Write less code](concise.md) has tips and tools for the code itself.
- [How it stays safe](safety.md) describes the checks, and what slimify can't know.
- [Command reference](reference.md) lists every option.
- [Ideas](ideas.md) is what may come later.
