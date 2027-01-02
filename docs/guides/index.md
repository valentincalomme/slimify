# Guides

Each guide answers one question. If slimify is new to you, [get started](../start/index.md) first.

## Make wheels smaller

<div class="grid cards" markdown>

- **[Slim a wheel](slimming.md)**

    What is removed, and how to go further than files.

- **[Choose your settings](profiles.md)**

    What your users can do without, for each kind of package.

- **[See what popular packages could save](study.md)**

    How much smaller the packages with the most downloads get, and what that means for traffic.

- **[Keep internal notes private](privacy.md)**

    What a wheel can give away about you, and what slimify can and can't do about it.

- **[Use the GitHub Action](action.md)**

    Slim, compare and check your wheels in one step.

- **[Use any build backend](backends.md)**

    How backends differ, and how to leave tests out from the start.

- **[Slim while Hatch builds](hatch.md)**

    A build hook, so that every wheel is small from the start.

- **[Work with coding agents](agents.md)**

    Instructions for agents such as Claude Code, Codex and Cursor.

</div>

## Keep an eye on the size

<div class="grid cards" markdown>

- **[See what a wheel is made of](makeup.md)**

    What takes the space, in a wheel and in its dependencies.

- **[Tidy compiled code](compiled.md)**

    Leave out symbols for debuggers and second copies when you build.

- **[See why a wheel grew](growth.md)**

    What a new version adds, compared with the last release.

- **[Chart the size of every release](history.md)**

    How your wheel grew over time, and what slimming would have saved.

- **[Limit the size](limits.md)**

    Stop wheels that are too large, with a GitHub Action or a hook.

- **[Use a private index](private-index.md)**

    Look up packages that are not on PyPI, and keep the password safe.

- **[Make a badge](badge.md)**

    Show in your README how large your wheel is, and how much you saved.

</div>

## Be sure that it works

<div class="grid cards" markdown>

- **[How it stays safe](safety.md)**

    What slimify checks, and what it can't know.

- **[Compare two wheels](verify.md)**

    Whether the smaller one still works, and passes your tests.

- **[Find what a package needs](diagnose.md)**

    Which docstrings it breaks without, and what to change.

- **[Solve problems](problems.md)**

    What messages mean, and what to do about them.

</div>

## Go beyond slimify

<div class="grid cards" markdown>

- **[Write less code](concise.md)**

    Tips and tools for the code itself.

- **[Make parts optional](extras.md)**

    Let people choose what they install, with extras and workspaces.

- **[Ship type stubs separately](stubs.md)**

    When types can be a development dependency, and how to make stubs.

</div>
