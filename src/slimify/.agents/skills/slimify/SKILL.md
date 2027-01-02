---
name: slimify
description: Make Python wheels smaller and keep them small with slimify. Use when working with the slimify command, its settings, GitHub Action or hook, or when someone wants to know what is in a wheel, leave tests or comments out of it, limit its size, or find out why it grew.
---

<!-- Written by `slimify skill`. Run it again after an update of slimify, instead of editing this. -->

# slimify

Slimify reads a finished wheel, and writes a smaller one without files that users don't need, such as tests. It works with every build backend. It also removes code for other versions of Python or systems if the name of the wheel says where it runs. Comments, docstrings and other code only go if the settings say so. It never changes the source code.

This describes the version of slimify that it came with. The full documentation is at <https://valentincalomme.github.io/slimify/>.

## Make a wheel smaller

1. Look for settings in `slimify.toml`, `.config/slimify.toml` or `pyproject.toml`, and for slimify in the workflows and git hooks. `slimify config` shows what is used, and where it comes from.
2. Build the wheel as the project does, for example with `uv build`.
3. Run `slimify inspect dist/*.whl`. It shows what takes the space, which files are unnecessary, and often which setting leaves them out of the build. Use that setting if you can, so that every build is small.
4. Run `slimify slim dist/*.whl --dry-run`. Read the list of what goes. A file that has to stay goes in `keep`.
5. Run `slimify slim dist/*.whl -o slimmed --verify`. It only writes the wheel if every module still imports as before.

## Settings

In `pyproject.toml`, or without the first line in `slimify.toml`:

```toml
[tool.slimify]
keep = ["greetings/tests/public/*"]
comments = ["directives", "todos"]
docstrings = ["private:all"]
max-size = "500kB"
```

- Only the first file with settings counts. They are not combined.
- Patterns are for paths once installed, so `src/greetings/core.py` is `greetings/core.py`. A `*` matches slashes too.
- `comments` takes `directives`, `todos`, `all`, or a pattern such as `# region*`. Licence notices always stay.
- `docstrings` takes `sections`, `doctests`, `details` or `all`, with a scope in front if you like, such as `private:all`.
- `code` removes parts of the code, such as `asserts`. Some of its values change what the package can do. With `none`, code for other versions and systems stays too.
- To protect one place in the source, write `# slimify: keep` on the line, or `# slimify: skip-file` in the file.

[Configuration](https://valentincalomme.github.io/slimify/reference/configuration/) has every setting, and [Choose your settings](https://valentincalomme.github.io/slimify/guides/profiles/) what fits each kind of package.

## Commands

| Command | What it does |
| --- | --- |
| `slimify inspect dist/*.whl` | Shows what a wheel is made of, and what is unnecessary. Changes nothing |
| `slimify slim dist/*.whl -o slimmed` | Writes a smaller wheel to another directory |
| `slimify check slimmed/*.whl` | Fails if a wheel holds unnecessary files or is over a limit. Use it in CI |
| `slimify compare dist/*.whl slimmed/*.whl` | Shows what makes the second wheel larger or smaller |
| `slimify history greetings -o size.svg` | Shows the size of every release of a package, and draws a chart |
| `slimify verify dist/*.whl slimmed/*.whl` | Imports every module of both wheels, and reports differences |
| `slimify diagnose dist/*.whl --docstrings all` | Finds the docstrings and files that the package breaks without |
| `slimify badge dist/*.whl` | Prints a badge with the size, for a README |
| `slimify config` | Shows every setting, and where it comes from |
| `slimify skill` | Writes these instructions to `.agents/skills` and `.claude/skills` |

`slimify COMMAND --help` lists the options. Add `--json` to `inspect`, `slim`, `compare`, `history` or `diagnose` for output that a program can read, and `--verbose` to see why something happened.

Exit code 1 means that a wheel fails `check`, `verify` or `slim --verify`. Exit code 2 means that something else is wrong, such as a mistake in the settings. [Messages](https://valentincalomme.github.io/slimify/reference/messages/) explains each one.

`verify`, `diagnose` and `slim --verify` run the code of the package. For the first two, its dependencies have to be installed next to slimify.

## Ask before you

- Remove docstrings or comments that nobody asked to remove. Editors show docstrings to people who use a library.
- Set `code`, or remove files with `remove`. Only the owner knows what other packages use.
- Raise `max-size` or `max-total-size` to make a check pass. `slimify compare` shows what grew.
- Use `--in-place`, which replaces the original wheel.

## More

- [Use the GitHub Action](https://valentincalomme.github.io/slimify/guides/action/), which slims, verifies and checks in one step
- [Limit the size](https://valentincalomme.github.io/slimify/guides/limits/), also with a git hook
- [Find what a package needs](https://valentincalomme.github.io/slimify/guides/diagnose/), when it breaks after slimming
- [Use it from Python](https://valentincalomme.github.io/slimify/reference/python/)
