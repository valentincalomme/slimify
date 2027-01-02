# Design decisions

These are the choices that shape slimify, with the reasons behind them. Read the one that touches your change before you start. If you disagree with one, open an issue and say what has changed since.

Each decision has a status:

- **Decided** by the maintainer. Changing it needs their agreement first.
- **Working choice**, made while building. It has reasons too, but a better idea is welcome.

## What slimify is

### Only what nobody can use goes by default

*Decided.* Without settings, slimify removes files such as tests, and code that can never run where the wheel can be installed. Everything else has to be asked for.

Removing docstrings breaks some packages. `import numpy.ma` fails without them, for example. Someone who tries slimify for the first time should get a wheel that works.

### It works on finished wheels

*Decided.* Slimify starts after the build, and doesn't depend on the build backend. All backends make the same kind of file, so one implementation covers all of them. Advice for one of them belongs in the documentation, on [Use any build backend](../guides/backends.md).

The exception is the setting that leaves files out of the build, which `inspect` and `check` suggest. It is only text, so slimming still works the same for every backend. Slimify only suggests a setting that the tests build a package with, and links to the guide when it isn't certain.

### A hook for Hatch, on top of the command

*Decided* that Hatch projects can [slim during the build](../guides/hatch.md), because a separate step is easy to forget. The hook only starts `slimify slim --in-place` on the finished wheel, so the settings, the report and the errors are the same, and slimify still doesn't depend on a backend.

These are *working choices*:

- The hook is in this package and not in one of its own, so there is one version to release and to ask for. Hatchling isn't a dependency, because it is always there when the hook runs. The price is one module that can't be imported without it.
- The hook takes no settings of its own. With two places for them, the command and the hook could make different wheels.
- A build stops when slimming fails, and the wheel is deleted. Otherwise someone could publish the original by mistake.

### Showing sizes is half of the goal

*Decided.* Slimify does not only make wheels smaller. It also shows what takes the space, including dependencies, and lets maintainers set a limit. Many wheels are large for a reason that no tool can remove, and only a person who sees it can act on it.

### Privacy is a reason to slim too

*Decided.* When a project is developed in private, its wheels can still disclose open bugs through tests, and internal notes through comments. Slimify is also there to prevent that.

It is a *working choice* that the defaults stay the same, and that the documentation is open about the limits. Slimify doesn't hide code, and only changes wheels. Someone who trusts it too much is worse off than someone who looks for themselves.

It is also a *working choice* that slimify doesn't search for passwords and keys. Other tools do that well, and [the guide](../guides/privacy.md#search-for-passwords-and-keys) shows how to use one on a wheel.

### `--build` builds like a release

*Working choice.* `--build` and the hook make the source distribution first, and the wheel from that, because `uv build` and `python -m build` do so too. A wheel straight from the project can have other files, and then the check is about a wheel that nobody gets. The price is time. In December 2026, the hook took about 6 seconds instead of 3 to build a small package. Compiled packages can lose more, because each build starts from a fresh copy and can't use what an earlier one compiled.

### Forbidding comments is a setting of its own

*Decided* that `slimify check` can refuse a wheel that still holds comments. It is a *working choice* that `forbid-comments` does this, and not `comments`. Without `--slim`, the hook checks a wheel before it is slimmed, so with one setting it would fail for everyone who lets slimify remove comments later.

What someone chose to keep is accepted. A module that can't be read is not, because a check that passes without looking gives false comfort.

### The hook checks the wheel as it is built

*Working choice.* `slimify check --slim`, also in the hook, checks what slimming would leave, but only for those who ask. If the hook always did that, it would never report an unnecessary file, and people who don't slim their wheels would publish it.

### A project can use its own version of slimify

*Working choice.* A project that has slimify in its lock file shouldn't have to keep the version of the hook and the action the same. The action has an input for it, `slimify-command`. For the hook there is only [an example](../guides/limits.md#use-the-version-in-your-lock-file), because a hook from this repository always needs a `rev`, which would be the second version again.

### Pure Python, without dependencies

*Decided* that it is pure Python, and a *working choice* that it has no dependencies. A tool against needless downloads should not cause many itself. It can also run from a checkout without being installed, and the GitHub Action does that.

The price is that slimify reads the conditions in requirements, such as `python_version < "3.12"`, with a small piece of code of its own.

### One package, with parts that could be split off

*Decided.* Slimify is one package, but a feature that few people need stays apart from the rest, so that it can become an extra later. Something that needs a dependency is an extra from the start, so the core keeps none. [Make parts optional](../guides/extras.md) shows both.

We tried it with `slimify history` in January 2027. As a package of its own it would make the wheel 7.6% smaller, about 7 kB, which doesn't outweigh a second project to release. That changes when it grows, for example with more charts.

It is a *working choice* how this is kept: only the command line may import the modules of `history`, `compare`, `diagnose`, `badge` and `skill`, and a rule in `.config/ast-grep.yml` checks that. The price is that what such a feature shares with the rest needs a module of its own. Moving one still takes some work, because its options and texts are with those of the other commands.

### Colours of our own instead of Rich

*Decided* that the command line has colour and shows progress, and a *working choice* to write the codes for that ourselves. Rich looks better, but with the packages that it needs it is a download of about 1.7 MB, more than 30 times as large as slimify. The little that slimify needs is in `_terminal`. The price is that there are no tables or boxes, and that we have to look after consoles on Windows ourselves.

### Python 3.11 and later

*Decided.* Every version that is supported is tested, and the next one is tried early.

## What it removes

### Small choices instead of levels

*Decided.* An earlier design had levels from careful to aggressive. Users want to combine things in ways that no level fits, such as "remove `noqa`, but keep my explanations" or "only the docstrings of private code". So `comments` and `docstrings` take kinds, parts and scopes.

### Every comment may go, except for licences

*Decided* that all comments may go for those who ask, including the ones for tools. A *working choice* that licence and copyright notices always stay, without a setting. Many licences ask you to keep the notice, and a mistake with that isn't visible in any test.

Two more *working choices* follow from this:

- A TODO or a comment for a tool inside a notice can go, because it is not a part of it. If it looks like a notice itself, as in `# Black: Copyright 2018`, it stays.
- In type stubs, comments for type checkers always stay. They can change what a stub means to the users of a package, and in old stubs, `# type: int` is the type hint itself.

### Scopes only add up

*Working choice.* `sections,private:all` means both, and nothing can be excluded. Then the order of the list doesn't matter, and it is always clear why something was removed. `# slimify: keep` protects a single docstring.

### Files can have settings of their own

*Decided* that patterns can include or exclude files, and give some files other rules. A *working choice* how: a list of `overrides`, as in mypy and ty, where the last match wins. A list has an order, and the keys of a TOML table don't.

Overrides only work in a file. An option for them would need a small language of its own, for something that belongs in the repository anyway. They stay in force next to `--comments` and `--docstrings`, because they often protect code that would break.

### A pattern that matches nothing is a warning

*Decided* that slimify says so, because a typing mistake in `keep` can remove a file that someone wanted to protect. A *working choice* that it is not an error. A file can be in the wheel for Windows only, and slimming a wheel for the second time leaves nothing for `remove` to match.

### Comments for slimify stay

*Decided* that code can say itself what has to stay, and that these comments never go. Slimming twice then gives the same result as slimming once. The price is a few bytes, and that users of the package can see them.

A *working choice* that they start with `# slimify:`, like those of other tools start with the name of the tool. `slimify check --forbid-comments` accepts them, and what they keep.

### Parts of the code can go, even if that saves little

*Decided.* Asserts, debug logs, type hints, spaces, and code for other versions or systems were left out at first, because they save little. They are there for those who want them. Only code for other versions and systems goes by default, and only if the name of the wheel says where it runs.

It is a *working choice* that these are kinds of one setting, `code`, without an `all`. Some are free, and others change what a package can do, so nobody should turn on all of them without reading what they are.

### The name of a wheel decides what goes by itself

*Decided* that slimify removes code for other versions and systems without a setting if a wheel is for specific ones, and that `slimify inspect` says what a general wheel could save. These are *working choices*:

- Only the name counts, and not `Requires-Python`. Almost every wheel has that, so slimify would change the code of nearly all of them unasked.
- Other values of `code` come on top of this, and `none` switches it off. If a value replaced the default, as for other settings, someone who asks slimify to remove more would get less.
- `slimify inspect` only mentions savings of at least 1%, because several wheels are a lot of work.
- It measures the version of Python that runs slimify. For the newest one that there could ever be, the estimate for typing-extensions was 24.8%, while its wheel for Python 3.13 got 14.7% smaller.

### Other dead code is for other tools

*Decided.* Slimify only removes code if the name of the wheel proves that it can't run. mypy and Vulture find other dead code, and then it can go from the source too. [Write less code](../guides/concise.md#find-dead-code) shows how. In January 2027, conditions such as `if False` and code behind a `return` took 44 bytes in the wheels of 45 popular packages together, so these are not worth a feature either.

### No code moves to another place in the program

*Working choice.* When only one branch is left, its code stays indented below a condition, and unused imports stay as well. An import can have an effect that slimify can't see. The price is a few bytes for each.

### No more than one statement on a line

*Working choice.* Tools for JavaScript write several statements on one line. In Python that would need a `;` between them. Measured on 42 packages, this made the compressed code larger, because a line break is already very common and costs next to nothing.

### Hints in classes stay

*Working choice.* Dataclasses, Pydantic, attrs and typed dictionaries read the hints in the body of a class. Slimify can't tell for certain which classes are free of that, because a parent class can be in another package.

### Type stubs are advice, not a feature

*Decided.* Moving types to a package of their own changes how a project is maintained. [Ship type stubs separately](../guides/stubs.md) explains how to do it, and slimify doesn't do it for you.

### Compiled code stays as it is

*Decided.* `slimify inspect` shows the symbols and copies in compiled code, with [advice for the build](../guides/compiled.md), and `slimify slim` leaves them in. Some projects ship symbols on purpose, for profilers and crash reports.

The usual tool also isn't safe on a finished wheel. In December 2026 we stripped the 424 compiled files of 25 packages and what they need. They all loaded as before after `strip` from GNU binutils 2.42. After `llvm-strip` 18, libraries of h5py, psycopg-binary and scipy no longer did. A slimmed wheel can't depend on which program someone has.

### Skills for coding agents stay whole

*Working choice.* A directory with a `SKILL.md` is written for agents, so names such as `examples` and `README.md` don't mean there what they mean elsewhere. The price is that a package with a skill at an unusual place, such as around its own code, keeps files that could go.

## How it stays safe

### Slimming is deterministic and idempotent

*Decided.* The same wheel and settings give the same result, and slimming that result changes nothing. Otherwise nobody can reproduce a problem, or check that a wheel was made from what its author says.

It is a *working choice* that this means the same files on every system, but the same bytes only on the same system. Python compresses with the zlib that it was built with. The same bytes everywhere would take a compressor of our own, or files that are not compressed.

The price is that the size of the new wheel has no say in what is removed. An earlier version kept the original if the new wheel wasn't smaller, and that could differ between systems.

### Follow the imports, don't trust names

*Working choice.* The first version only had rules for paths. On real wheels, these flagged `django.test`, the files that `boto3` and `botocore` read, and the C sources that Cython and Numba use for compiling. Now imports and names in strings can clear a file. See [How it finds unnecessary files](files.md).

The price is that some files stay that could go. That is the right side to be wrong on.

### Cut characters, and compare the program

*Working choice.* Writing code back from a syntax tree would be simpler, but it changes every line, and mistakes would be hard to see. Slimify cuts exact pieces out, keeps the line numbers, and compares the programs. See [How it changes code](code.md).

### Ask pip about dependencies

*Working choice.* Working out versions is hard, and users would notice each difference with what they really get. pip can answer without installing anything. The price is that it only answers for the system it runs on.

### Show a log when asked, and don't write files

*Working choice.* Slimify prints its log with `--verbose`, and doesn't keep a log file for each run as npm does. Most failures happen again when the command runs again, and files that nobody asked for are clutter for a tool against clutter. The price is that you have to run a command twice to see why it failed.

### Show the settings as a settings file

*Decided* that users can list the settings that slimify uses. A *working choice* that the list is valid TOML, with the place of each value in a comment. Then a maintainer can save the output from an issue and have the same settings, and a test can check that nothing is missing. JSON would be easier for other programs, but it has no comments.

The list is meant to be pasted in public. So it shows only the server of an index, also when there is no password in front of it, because some indexes put a token in the path.

### Settings files have the names and order of mise

*Decided* that slimify looks for its file in the same places as mise, in the same order, with `pyproject.toml` last. A *working choice* that it stops at the first file. mise also combines files, and reads personal ones and those in directories above. With those, the same project could give another wheel on another computer.

### Ask the index about earlier releases

*Working choice.* `slimify history` asks the index itself, because pip has no command for what it needs. pip doesn't tell when a release came out, and only knows wheels that can be installed here. The history of a package with compiled code would then start at the first release for the Python that runs slimify.

The price is that a password in a `.netrc` file or a keyring is not found, only one in the address. Slimify sends that to the server in the address, and to no other.

### Draw the chart without a library

*Working choice.* A chart with two lines is a short text file in SVG, and a library for it would be many times as large as slimify. An SVG also stays sharp, and can follow light and dark mode.

### Leave passwords to pip

*Working choice.* A private index often needs a password. pip can already find one in an address, a `.netrc` file or a keyring, so slimify never looks for one itself. The price is that files are downloaded when the index doesn't tell their size without a password.

Slimify refuses a password in a settings file, because those are usually committed. There is no setting for a second index, because pip then takes the highest version from either, also when a stranger published it under the name of a private package.

### Search for what is needed

*Decided* that slimify helps maintainers to find the few docstrings that a package can't do without. A *working choice* that it does so by halves, and with imports or a command of the user. Reading the code can't tell this reliably, since a docstring can be used far away from where it is written.

### Instructions for agents come with the package

*Decided* that agents should get instructions with the package. How is a *working choice*:

- The text is a file in the package, so it describes the version that someone has, and needs no internet. A link to this site would show the last release only.
- `slimify skill` copies it to a project, because most people install slimify as a tool, where agents don't look. It never replaces a file that it didn't write.
- The format is that of [Agent Skills](https://agentskills.io), and the place in the package that of [Library Skills](https://library-skills.io), which FastAPI and Typer use too.

The price is a few kilobytes in every install, and a text that repeats part of the documentation. So `tests/usage/test_skill.py` runs what it shows.

## How the project is run

### uv builds the package

*Decided.* The build backend is uv's own. It only puts the package in the source distribution, and what `pyproject.toml` lists. Hatchling takes every file that `.gitignore` doesn't rule out, and it skips a `.gitignore` that starts with `*`, as ours does. A `.env` file could then end up on PyPI. The price is that the version is in both `pyproject.toml` and the code. `just release` changes both.

### Examples are tests

*Decided.* Each example in the documentation is run by the tests. See [Write documentation](documentation.md).

### Slimify shows its features on itself

*Decided.* Where possible, the guides show what a feature does to slimify's own wheel and code. A *working choice* that this is worked out when the site is built, so it is always right and no pull request has to update it.

The price is that these parts can't be read on GitHub, and that a change in slimify can change a page without anyone looking at it.

### Slimify slims its own wheel

*Decided.* The wheel on PyPI has no comments and no private docstrings, and only the first line of the public ones. The code loses what it can do without, such as spaces and empty lines. Most people use slimify as a command. Using it from Python is for advanced users, who can [look things up](../reference/python.md). The price is that editors show less, and that people who read the installed code have to look in the repository for the reasons behind it. The line numbers in an error also differ from those in the repository, but Python still shows the line itself.

A *working choice* that hints of functions stay, because type checkers read them in projects that use slimify, and that debug logs stay, because `--verbose` shows them.

### The code is the source of the reference

*Decided.* The descriptions of commands, options and settings are written once, in the code, and the reference is made from them when the site is built. A second text would get old, and no test can tell whether a description is still true to the code.

The price is that these texts also have to work in a terminal, so they have no links. Explanations belong in the guides.

### The documentation covers whatever the code can do

*Decided.* Someone who runs into a message or a special case has to find it in the documentation. A *working choice* how: tables of names and the Python reference are made from the code, and tests compare the rest, such as [messages](../reference/messages.md), with the code. See [What has to be documented](documentation.md#what-has-to-be-documented).

mkdocstrings makes the Python reference, because Zensical supports it and we don't have to maintain it. The price is about ten more packages for those who build the documentation.

### Diagrams are written in D2

*Decided*, because D2 looks better than Mermaid. A *working choice* that the drawings are made when the site is built, so the repository holds no pictures. Visitors no longer download Mermaid from another site either. The price is that GitHub, which can draw Mermaid, only shows the code of a diagram, and that building the documentation needs a program that doesn't come from PyPI.

### Full coverage, with property tests

*Decided.* The fast tests cover every line and branch. It is a *working choice* that this includes the code that fills the documentation, and that no comment can leave a line out. Hypothesis helps where a rule holds for every input. Mutation testing is useful now and then, but developers run it by hand and it isn't part of the repository.

### Tools have their settings in `.config`

*Decided.* `pyproject.toml` is only about the package, and each tool has its own file in `.config`. A diff then shows which of the two changed, and the top of the repository stays short. The price is that most tools don't look there, so without `just` they need an option to [find their settings](setup.md#where-the-settings-are).

### Existing tools over our own scripts

*Decided.* Each script has to be maintained. For example, a script for releases was replaced with bump-my-version, towncrier and a few lines in the `justfile`, and a script for the format of commits and changelog entries with Commitizen and a few patterns.

### The documentation describes the last release

*Decided* that people don't read about features that they can't install yet. A *working choice* how: the last release has the main address, and `main` is next to it in [`dev`](documentation.md#what-gets-published). Zensical has no versions of its own yet. Its replacement for now, a copy of mike, needs a second long-lived branch and would move every page to another address.

The price is that a correction in the text waits for the next release, and that there is no menu to choose a version.

### Files that a tool makes stay out of the repository

*Decided* that there is one way to handle them. How it works is a *working choice*. They are made when the documentation is published, and a git hook refuses them in a commit. So they are never older than what they are made from, and no workflow has to push to a branch. The price is that a pull request doesn't show how they change, and that publishing takes a minute longer when the recording has to be made again.

A file stays in the repository when something reads it there, such as `uv.lock` or an example that the tests compare. [Files that a tool makes](documentation.md#files-that-a-tool-makes) lists them.

## Add a decision

Write one when a choice shapes later work and is costly to reverse. Do it before you build, in the same pull request or an earlier one. Give it a short title that states the choice, a status, the reason, and what it costs. If a decision changes, change the text here. The history of the file has the old one.
