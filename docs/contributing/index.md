# Contribute

This part of the documentation is for people who want to change slimify, and for the agents that help them. You don't need it to use slimify.

## Find your way

| You want to | Read |
| --- | --- |
| Set up the project and make a small change | [Make your first change](first-change.md) |
| Look up a command, or the rules for commits, pull requests, the changelog and releases | [Workflow and rules](workflow.md) |
| Know which module does what | [How slimify is built](architecture.md) |
| Change which files are removed | [How it finds unnecessary files](files.md) |
| Change how comments and docstrings are removed | [How it changes code](code.md) |
| Change `verify`, `diagnose` or `--dependencies` | [How it runs and measures packages](running.md) |
| Write a test or a page of this documentation | [Tests and documentation](testing.md) |
| Know why something is the way it is | [Design decisions](decisions.md) |
| See what may come later | [Ideas](../ideas.md) |

## Ways to help

- **Report a wheel that slimify gets wrong.** A file that it should have kept is the most useful report there is. Name the package and its version, so that others can try it.
- **Improve a page** that left you with a question.
- **Fix a bug**, starting with a test that fails because of it.
- **Build something new.** Open an [issue](https://github.com/valentincalomme/slimify/issues) first if it adds an option or changes a default, so that you don't build something that doesn't fit.

## What matters most here

1. **The package still works.** When slimify isn't sure, it leaves things as they are. A wheel that is a little too large is better than one that is broken.
2. **Users choose.** By default only unnecessary files go. Everything that changes code has to be asked for.
3. **Claims are tested.** This is true for the code, and for every example that this documentation shows.
4. **Little to maintain.** An existing tool with a few settings is better than a script of our own.
