# Contribute

This part of the documentation is for people who want to change slimify, and for the agents that help them. You don't need it to use slimify.

Read it in the [documentation of the version in development](https://valentincalomme.github.io/slimify/dev/contributing/), because the one of the last release can be behind `main`.

## Find your way

<div class="grid cards" markdown>

- :lucide-circle-dot:{ .lg .middle } **[Raise an issue](issues.md)**

    Report a problem, suggest something or ask a question. No code needed.

- :lucide-sprout:{ .lg .middle } **[Make your first change](first-change.md)**

    One small change, from cloning to a pull request.

- :lucide-wrench:{ .lg .middle } **[Set up the project](setup.md)**

    The tools, all commands, and what to do when a linter complains.

- :lucide-flask-conical:{ .lg .middle } **[Write tests](testing.md)**

    Which test goes where, and what has to be covered.

- :lucide-book-open:{ .lg .middle } **[Write documentation](documentation.md)**

    How examples are tested, and how to add a page.

- :lucide-git-pull-request:{ .lg .middle } **[Commits and pull requests](pull-requests.md)**

    The formats for titles, commits and the changelog.

- :lucide-tag:{ .lg .middle } **[Release a version](releasing.md)**

    How a version gets to PyPI, for maintainers.

- :lucide-layers:{ .lg .middle } **[How slimify is built](architecture.md)**

    The modules, how they fit together, and the rules they follow. Three more pages explain how it [finds files](files.md), [changes code](code.md) and [runs packages](running.md).

- :lucide-scale:{ .lg .middle } **[Design decisions](decisions.md)**

    Why things are the way they are. [Ideas](ideas.md) has what may come later.

</div>

## Ways to help

- **[Report a wheel](issues.md) that slimify gets wrong.** A file that it should have kept is the most useful report there is. Name the package and its version, so that others can try it.
- **Improve a page** that left you with a question, or [say what is unclear](issues.md).
- **Fix a bug**, starting with a test that fails because of it.
- **Build something new.** [Raise an issue](issues.md) first if it adds an option or changes a default, so that you don't build something that doesn't fit.

## What matters most here

1. **The package still works.** When slimify isn't sure, it leaves things as they are. A wheel that is a little too large is better than one that is broken.
2. **Users choose.** By default only unnecessary files go, and code that can't run where the wheel does. Everything else has to be asked for.
3. **Claims are tested.** This is true for the code, and for every example that this documentation shows.
4. **Little to maintain.** An existing tool with a few settings is better than a script of our own.
