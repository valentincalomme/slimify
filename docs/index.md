---
title: Slimify
hide:
  - navigation
  - toc
  - path
---

<div class="hero" markdown>

![Logo of slimify](assets/logo.svg)

# Slimify

Keep Python wheels tidy and small. Slimify finds the files that your users never need, such as tests and development leftovers, and writes a smaller wheel without them.

[Get started](start/index.md){ .md-button .md-button--primary }
[Guides](guides/index.md){ .md-button }

</div>

<div class="demo" markdown>

![A terminal, where slimify inspect lists the tests in a wheel, and slimify slim writes a wheel without them that is 46.3% smaller](assets/demo.gif)

</div>

## What it does

<div class="grid cards" markdown>

- :lucide-search:{ .lg .middle } **Shows what takes the space**

    ---

    See how much of a wheel is code, tests, data or docstrings, and what its dependencies add.

    [See what a wheel is made of](guides/makeup.md)

- :lucide-package-minus:{ .lg .middle } **Makes wheels smaller**

    ---

    Unnecessary files go by default. Comments and docstrings only go if you ask, and you choose which.

    [Slim a wheel](guides/slimming.md)

- :lucide-gauge:{ .lg .middle } **Guards the size**

    ---

    Set a limit, and a GitHub Action or a git hook tells you when a wheel goes over it.

    [Limit the size](guides/limits.md)

- :lucide-shield-check:{ .lg .middle } **Checks that it still works**

    ---

    Every changed module has to stay the same program. Compare both wheels by importing them.

    [How it stays safe](guides/safety.md)

- :lucide-stethoscope:{ .lg .middle } **Finds what is needed**

    ---

    Some packages break without a few of their docstrings. Slimify finds those, and the line that needs them.

    [Find what a package needs](guides/diagnose.md)

- :lucide-blocks:{ .lg .middle } **Fits your project**

    ---

    It works with every build backend, has no dependencies, and reads its settings from `pyproject.toml`.

    [Use any build backend](guides/backends.md)

</div>

## Share only what you mean to

Smaller is not the only reason. If your code is developed in private, a wheel can still tell the world about it: a test that shows an open bug, or a TODO that names a customer. Slimify removes tests by default, and comments if you ask.

[Keep internal notes private](guides/privacy.md) also explains what slimify can't hide.

## Try it

--8<-- "docs/start/index.md:install"

Then write a smaller copy of a wheel:

```console
--8<-- "tests/usage/slim.console"
```

[Your first small wheel](start/first-wheel.md) takes you through every step.

## What to expect

--8<-- "README.md:savings"
