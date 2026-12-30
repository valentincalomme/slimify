# Slimify

Keep Python wheels tidy and small.

Wheels often hold files that their users never need, such as tests, C sources and development leftovers. Everyone who installs the package downloads them. Slimify finds them, and writes a smaller wheel without them.

![A terminal, where slimify inspect lists the tests in a wheel, and slimify slim writes a wheel without them that is 46.3% smaller](demo.gif)

## Install

The first release is being tried out, as version 0.1.0rc1. Give that version when you install it, because without it you get an older, empty package. You need Python 3.11 or later. Slimify has no dependencies, and works with [every build backend](backends.md).

```bash
uv tool install slimify==0.1.0rc1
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

New to slimify? Follow the tutorials:

- [Your first small wheel](tutorial.md) takes ten minutes, and shows every step from building to checking.
- [Slim every release](automate.md) lets GitHub Actions do the work.

Do something specific:

- [Choose your settings](profiles.md) helps you to decide what your users can do without.
- [See what a wheel is made of](makeup.md) explains the report of `slimify inspect`.
- [Slim a wheel](slimming.md) explains what is removed, and how to go further than files.
- [Use any build backend](backends.md) shows how backends differ, and how to leave tests out from the start.
- [Limit the size](limits.md) stops wheels that are too large, with a GitHub Action or a hook.
- [Compare two wheels](verify.md) finds out whether the smaller one still works.
- [Find what a package needs](diagnose.md) shows which docstrings it breaks without, and what to change.
- [Make a badge](badge.md) shows the world how much you saved.
- [Solve problems](problems.md) explains messages, and what to do about them.

Look something up:

- [Configuration](configuration.md) lists every setting, and where it can be.
- [Command reference](reference.md) lists every option.
- [Use it from Python](python.md) is for your own build scripts.

Read more:

- [How it stays safe](safety.md) describes the checks, and what slimify can't know.
- [Write less code](concise.md) has tips and tools for the code itself.
- [Ship type stubs separately](stubs.md) shows when types can be a development dependency, and how to make stubs.

Do you want to change slimify itself? [Contribute](contributing/index.md) shows how to start, how it is built, and why.
