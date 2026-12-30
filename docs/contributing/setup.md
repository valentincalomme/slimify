# Set up the project

## Install the tools

You need [uv](https://docs.astral.sh/uv/) and [just](https://just.systems). [mise](https://mise.jdx.dev) installs both, in the same versions as CI:

```bash
mise trust
mise install
mise exec -- just install
```

With [mise activated](https://mise.jdx.dev/getting-started.html) in your shell, `just` works in this folder from then on. Otherwise, put `mise exec --` in front of it.

The versions are in `mise.toml`, and `mise.lock` has their checksums. You can also install uv and just in another way. `uv tool install rust-just` installs just, for example. Then use uv 0.14 or later.

The repository also has a [devcontainer](https://containers.dev), which sets all of this up in Docker. In VS Code, run "Dev Containers: Clone Repository in Container Volume". On GitHub, choose "Code" and then "Codespaces". If you open a folder in the container that you also use outside of it, run `just install` again when you switch, because both share the git hooks.

uv downloads every version of Python that you don't have yet. [prek](https://prek.j178.dev) runs the git hooks, and `just install` sets it up.


## Commands

| Command | What it does |
| --- | --- |
| `just` | List all commands |
| `just install` | Set up `.venv` and the git hooks |
| `just check` | Run the linters, type checker and tests |
| `just coverage` | Run the fast tests, and check that they cover every line and branch |
| `just fix` | Fix what the linter can fix, and format the code |
| `just check-commits` | Check the messages of the commits that are not on `main` yet |
| `just check-change` | Check that your branch has an entry for the changelog |
| `just docs` | Build the documentation |
| `just links` | Find dead links in the documentation, the README and the code |
| `just record` | Record the terminal again, for the README and the documentation |
| `just test-on 3.14` | Run the tests on one version of Python |
| `just test-quick 3.14` | The same, without the slow tests that run other test suites |
| `just test-lowest` | Run the tests on the oldest Python, with the lowest versions that `pyproject.toml` allows |
| `just test-highest` | Run the tests on the newest Python, with the newest versions that exist |
| `just test-all` | Run the tests on every supported version, and with the lowest and highest dependencies |
| `just test-upcoming` | Run the tests on the Python that is still in development |

`just test` and the commands that start with it, except `test-all`, also take options for pytest, as in `just test-on 3.14 -k badge`. CI calls the same commands.

`test-on`, `test-lowest`, `test-highest`, `test-all` and `test-upcoming` use an environment of their own. They don't change `.venv` or `uv.lock`.

## When a linter complains

[Ruff](https://docs.astral.sh/ruff/) runs with every rule on, except those that `pyproject.toml` turns off and gives a reason for. When it reports something, try these in order:

1. Change the code. `just fix` does it for you where it can.
2. If the rule is wrong about this line, say why in a comment, and put `# ruff: ignore[name-of-the-rule]` on the line below it. `just lint` refuses such an exception without a comment above it, also one for another tool, such as `# ty: ignore[name-of-the-rule]`.
3. If the rule doesn't fit a whole folder, turn it off in the `.ruff.toml` of that folder, with the reason. `tests` and `tests/usage` have one. Each adds to the settings of the folder above it. `src/slimify` can't have one, because it would end up in the wheel.
4. If it doesn't fit anywhere, turn it off in `pyproject.toml`.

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

[ast-grep](https://ast-grep.github.io) refuses `list`, `dict`, `set`, `frozenset`, `frozendict` and `tuple[str, ...]` as the type of a parameter in `src`, with the rule in `ast-grep.yml`. Ruff has no such rule. No tool can tell whether a more abstract type would do, so look at that in a review. If the rule is wrong about a line, put `# ast-grep-ignore: abstract-parameter` above it, with the reason.
