---
render_macros: true
---

{# The commands and their texts come from the justfile, so change them there. #}

# Set up the project

## Install the tools

The easiest way is to use mise or the devcontainer. Both give you the same versions as CI, and get other tools when a command needs them.

### With mise

Install [mise](https://mise.jdx.dev/getting-started.html), and run this in your clone:

```bash
mise trust
mise install
mise exec -- just install
```

With [mise activated](https://mise.jdx.dev/getting-started.html) in your shell, `just` works in this folder from then on. Otherwise, put `mise exec --` in front of it.

### With the devcontainer

The [devcontainer](https://containers.dev) sets all of this up in Docker, so you install nothing else. In VS Code, run "Dev Containers: Clone Repository in Container Volume". On GitHub, choose "Code" and then "Codespaces". If you open a folder in the container that you also use outside of it, run `just install` again when you switch, because both share the git hooks.

### On your own system

You can also install the tools yourself. Only the first two are always needed:

| Tool | Needed for | Version |
| --- | --- | --- |
| [uv](https://docs.astral.sh/uv/) | Everything | `.config/mise.toml`, or later |
| [just](https://just.systems) | Everything | `.config/mise.toml`, or later |
| [D2](https://d2lang.com/tour/install/) | `just docs`, `just serve-docs` and `just links` | `.config/mise.docs.toml` |
| [VHS](https://github.com/charmbracelet/vhs), [ffmpeg](https://ffmpeg.org) and [JetBrains Mono](https://www.jetbrains.com/lp/mono/) | Recording the terminal, which CI does for you | `.config/mise.record.toml` |

Then run `just install`. `just record` and `just upgrade` need mise. Without it, `uv run vhs docs/demo.tape` makes one recording.

### What these install

uv downloads every version of Python that you don't have yet. [prek](https://prek.j178.dev) runs the git hooks, and `just install` sets it up.

## Commands

`just` lists all commands, in the same groups as here:

{% for group, commands in recipes.items() %}
| {{ group | capitalize }} | What it does |
| --- | --- |
{% for command, text in commands.items() -%}
| `{{ command }}` | {{ text }} |
{% endfor %}
{% endfor %}

`just test` and the commands that start with it, except `test-all`, also take options for pytest, as in `just test-on 3.14 -k badge`. CI calls the same commands.

`test-on`, `test-lowest`, `test-highest`, `test-all` and `test-upcoming` use an environment of their own. They don't change `.venv` or `uv.lock`.

## Where the settings are

`pyproject.toml` describes the package: its metadata, its dependencies and how it is built. The tools have their own files in `.config`, so a diff shows whether the package changed or a tool.

mise, rumdl and Tombi find their files there by themselves. The other tools don't look in `.config`, so the commands in the `justfile` tell them where to look. If you run a tool without `just`, do the same:

```console
uv run pytest -c .config/pytest.toml --rootdir . tests/test_badge.py
```

Ruff is the exception. Editors run it without `just`, so each folder with code has a small `.ruff.toml` that points to `.config/ruff.toml`.

These files are in another place:

| File | Why |
| --- | --- |
| `.pre-commit-config.yaml` | The git hooks and `prek run` look for it there |
| `.github/actionlint.yml`, `.github/zizmor.yml` | actionlint only looks in `.github`, and zizmor's file is next to it |
| `zensical.toml` | Zensical wants `docs` to be in the same folder as its settings, or below it |
| `justfile` | `just` looks for it in this folder and those above it |
| `action.yml`, `.pre-commit-hooks.yaml` | Other repositories that use slimify look for them there |

## What checks which files

`just lint` runs all of these, and so do CI and the git hook. `just fix` formats the same files.

| Files | Checked by | Formatted by |
| --- | --- | --- |
| Python | [Ruff](https://docs.astral.sh/ruff/), [ast-grep](https://ast-grep.github.io) and [deptry](https://deptry.com) | Ruff |
| Markdown | [rumdl](https://rumdl.dev) | rumdl |
| TOML | [Tombi](https://tombi-toml.github.io/tombi/) | Tombi |
| YAML | [ryl](https://github.com/owenlamont/ryl) | ryl |
| Workflows | [actionlint](https://github.com/rhysd/actionlint) with [ShellCheck](https://www.shellcheck.net), and [zizmor](https://docs.zizmor.sh) | ryl |
| Actions | zizmor | ryl |
| Forms for issues | [check-jsonschema](https://check-jsonschema.readthedocs.io), as a git hook | ryl |
| `justfile` | just | just |
| All files | The hooks that are part of prek, for things like stray spaces and private keys | |

These are left out on purpose:

- The Python examples in the `.txt` files of `tests/usage` show code before and after a change.
- The pages with the commands contain loops, which rumdl takes for broken tables.
- The Dockerfile, the JSON and the CSS are one short file each, so they only get the checks for all files.

`uv.lock` has the version of every tool except just, which is in `.config/mise.toml`. The git hooks have no versions of their own, so they can't differ from CI.

## When a linter complains

[Ruff](https://docs.astral.sh/ruff/) runs with every rule on, except those that `.config/ruff.toml` turns off and gives a reason for. When it reports something, try these in order:

1. Change the code. `just fix` does it for you where it can.
2. If the rule is wrong about this line, say why in a comment, and put `# ruff: ignore[name-of-the-rule]` on the line below it. `just lint` refuses such an exception without a comment above it, also one for another tool, such as `# ty: ignore[name-of-the-rule]`.
3. If the rule doesn't fit a whole folder, turn it off in the `.ruff.toml` of that folder, with the reason. `src`, `docs`, `tests` and `tests/usage` have one. The first three add to `.config/ruff.toml`, and `tests/usage` adds to `tests`. `src/slimify` can't have one, because it would end up in the wheel.
4. If it doesn't fit anywhere, turn it off in `.config/ruff.toml`.

A new version of Ruff can bring new rules, which are on from the start. `uv.lock` has the version, so they only show up in the pull request that upgrades it.

## The types of parameters

A parameter asks for no more than the function uses, and the more abstract its type, the better:

| The function | Type from `collections.abc` |
| --- | --- |
| Loops over it once | `Iterable` |
| Only uses `in` | `Container` |
| Only uses `len()` | `Sized` |
| Does several of these, or loops more than once | `Collection` |
| Uses an index or a slice | `Sequence` |
| Looks up keys | `Mapping` |
| Changes it | `MutableSequence`, `MutableMapping` or `MutableSet` |

There are three reasons for this:

- **Callers have more choice.** They can pass a tuple, a set or a generator without making a list of it first.
- **Subtypes fit.** A `list[bool]` is not a `list[int]`, because a function could add a number to it. `list` is invariant. The types above that can't change anything are covariant, so a `list[bool]` is an `Iterable[int]`.
- **Functions fit in more places.** The parameters of a function are contravariant: one that takes an `Iterable[str]` can be used where a function that takes a `list[str]` is expected, and not the other way around.

What a function returns is the opposite. There, a precise type such as `list[str]` gives the caller the most.

Take care with `Iterable`. A generator is empty after the first loop, and the type checker doesn't notice a second one.

[ast-grep](https://ast-grep.github.io) refuses `list`, `dict`, `set`, `frozenset`, `frozendict` and `tuple[str, ...]` as the type of a parameter in `src`, with the rule in `.config/ast-grep.yml`. Ruff has no such rule. No tool can tell whether a more abstract type would do, so look at that in a review. If the rule is wrong about a line, put `# ast-grep-ignore: abstract-parameter` above it, with the reason. Another rule in that file keeps [features that could be split off](decisions.md#one-package-with-parts-that-could-be-split-off) apart.
