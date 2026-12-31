# Contributing

Thank you for helping! Everything you need is in the [documentation for contributors](https://valentincalomme.github.io/slimify/dev/contributing/). To read it here instead, open the files in [docs/contributing](docs/contributing).

| You want to | Read |
| --- | --- |
| Report a problem, suggest something or ask a question | [Raise an issue](https://valentincalomme.github.io/slimify/dev/contributing/issues/) |
| Start with a small change | [Make your first change](https://valentincalomme.github.io/slimify/dev/contributing/first-change/) |
| Install the tools, or look up a command | [Set up the project](https://valentincalomme.github.io/slimify/dev/contributing/setup/) |
| Commit, or open a pull request | [Commits and pull requests](https://valentincalomme.github.io/slimify/dev/contributing/pull-requests/) |
| Know how slimify works inside | [How slimify is built](https://valentincalomme.github.io/slimify/dev/contributing/architecture/) |

The easiest way to start is with [mise](https://mise.jdx.dev/getting-started.html):

```bash
mise trust && mise install   # installs uv and just
mise exec -- just install    # sets up .venv and the git hooks
mise exec -- just check      # runs the linters, type checker and tests
```

A devcontainer does the same in Docker. You can also [install the tools yourself](https://valentincalomme.github.io/slimify/dev/contributing/setup/#on-your-own-system).
