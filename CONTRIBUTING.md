# Workflow and rules

This page has the commands and rules for working on slimify. The [documentation for contributors](https://valentincalomme.github.io/slimify/contributing/) also takes you through [a first change](https://valentincalomme.github.io/slimify/contributing/first-change/), and explains [how slimify is built](https://valentincalomme.github.io/slimify/contributing/architecture/) and [why](https://valentincalomme.github.io/slimify/contributing/decisions/).

## Setup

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
| `just record` | Record the terminal again, for the README and the documentation |
| `just test-on 3.14` | Run the tests on one version of Python |
| `just test-quick 3.14` | The same, without the slow tests that run other test suites |
| `just test-lowest` | Run the tests on the oldest Python, with the lowest versions that `pyproject.toml` allows |
| `just test-highest` | Run the tests on the newest Python, with the newest versions that exist |
| `just test-all` | Run the tests on every supported version, and with the lowest and highest dependencies |
| `just test-upcoming` | Run the tests on the Python that is still in development |

`just test` and the commands that start with it, except `test-all`, also take options for pytest, as in `just test-on 3.14 -k badge`. CI calls the same commands.

`test-on`, `test-lowest`, `test-highest`, `test-all` and `test-upcoming` use an environment of their own. They don't change `.venv` or `uv.lock`.

## Tests

The tests have to cover every line and every branch, and `just coverage` fails below 100%. Tests that install wheels or start other test suites are left out of that, so the fast tests have to do it by themselves. If a line can't be reached, remove it instead of excluding it.

**Slow tests** run the test suites of other packages, or that of slimify itself, before and after slimming. Mark such a test with `@pytest.mark.slow`.

A pull request runs the slow tests on Linux, with the lowest and highest versions. The other tests run there on every Python version, and on macOS and Windows on the oldest and newest. A release and a weekly run do everything everywhere. If a test fails there but passed in your pull request, `just test-on` runs the same tests for one version of Python.

**Property tests** are in `tests/test_properties.py`. [Hypothesis](https://hypothesis.readthedocs.io) makes up input and looks for an example that breaks a rule. Add one when you can say what is always true, such as "a slimmed wheel holds everything that the report doesn't mention", or when there is something to compare with, such as pip. When it finds a bug, add that example to an ordinary test too. Pull requests use the same examples each time, so they never fail by chance. `just explore` tries 5,000 new examples for each test. Run it after you change what they test. CI runs it every week.

**Expected failures** describe what slimify should do but doesn't do yet. Write the test first, and mark it:

```python
@pytest.mark.xfail(raises=AssertionError, reason="the badge rounds 99.6% to 100%, see #12")
```

- When you find a bug, add a test that shows it, even if you don't fix it now. Without a fix, that is a pull request of its own, with a link to the issue in `reason`.
- When you build something new, you can commit the marked tests first. The checks then pass on every commit.
- When the test passes, pytest fails until you remove the mark. So remove it in the commit that makes the test pass, and keep the test.

`raises` makes sure that the test fails for the reason you expect. Any other error is still a failure. For a crash, name the exception instead of `AssertionError`.

## Linting

[Ruff](https://docs.astral.sh/ruff/) runs with every rule on, except those that `pyproject.toml` turns off and gives a reason for. When it reports something, try these in order:

1. Change the code. `just fix` does it for you where it can.
2. If the rule is wrong about this line, say why in a comment, and put `# ruff: ignore[name-of-the-rule]` on the line below it.
3. If the rule doesn't fit a whole folder, turn it off in the `.ruff.toml` of that folder, with the reason. `tests` and `tests/usage` have one. Each adds to the settings of the folder above it. `src/slimify` can't have one, because it would end up in the wheel.
4. If it doesn't fit anywhere, turn it off in `pyproject.toml`.

A new version of Ruff can bring new rules, which are on from the start. `uv.lock` has the version, so they only show up in the pull request that upgrades it.

## The terminal recording

`docs/demo.gif` is at the top of the README and the documentation. [VHS](https://github.com/charmbracelet/vhs) makes it from the script `scripts/demo.tape`.

When you push a change to a `.tape` file, the `record` workflow makes the recording again and adds it to your branch as a commit. So you don't need VHS yourself. Run `git pull` before you continue, and look at the new recording in the pull request. If a command in the script fails, so does the workflow. In a fork, turn on Actions first, or run `just record`.

When the output of `slimify inspect` or `slimify slim` changes but the script doesn't, start the [workflow](https://github.com/valentincalomme/slimify/actions/workflows/record.yml) by hand on your branch. No check notices that the recording is old.

To try out a script, use `just record`. It needs VHS 2 or later and ffmpeg.

## Pull requests and commits

A pull request makes one change that you can describe in one sentence. If its title needs the word "and", it is probably two. Start each one from `main`, not from another open pull request.

Pull requests are squashed: each becomes one commit on `main`, with the title of the pull request as its first line and your commits listed below it. So the title and every commit have the same format:

```text
feat: limit the size of a wheel

Wheels grow without anyone noticing. A limit makes CI fail before
such a wheel is released.
```

- The first line is `type: description`, with at most 72 characters. The description starts with a verb in lowercase, as in "add" or "fix", and has no period at the end.
- Leave out a scope, as in `feat(cli):`. Put an exclamation mark before the colon if the change breaks something for users, as in `feat!: remove licenses by default`.
- If the first line doesn't say why, explain it after an empty line. Also mention what you tried and dropped. The next person or agent who works on the branch can't see that in the code.

| Type | Use it when |
| --- | --- |
| `feat` | Users can do something new |
| `fix` | Something that was wrong for users now works |
| `perf` | It does the same, but faster or with less memory |
| `refactor` | The code changed, but what it does stayed the same |
| `docs` | Only documentation changed |
| `test` | Only tests changed |
| `build` | The package, its dependencies or the way it is built changed |
| `ci` | The workflows on GitHub changed |
| `chore` | Nothing above fits |

`just install` adds a git hook that checks each message when you commit. A pull request checks its title and all its commits. [Commitizen](https://commitizen-tools.github.io/commitizen/) does this, with a pattern in `pyproject.toml`. Messages that git writes for a merge or a revert are fine as they are.

If a commit fails the check, `just check-commits` shows which one. Change the last message with `git commit --amend`, or older ones with `git rebase -i origin/main`, and push with `--force-with-lease`.

### Changelog entries

An entry is a file in `changes` with one line of text. The file is named after the pull request and the kind of change, as in `12.added.md`. `just lint` checks these rules, with patterns in `.pre-commit-config.yaml`:

| Kind | Starts with | Example |
| --- | --- | --- |
| `added` | Add | Add `slimify badge`, which makes a badge with the percentage saved. |
| `changed` | Any verb | Show sizes in kB instead of KiB. |
| `deprecated` | Deprecate | Deprecate `--fast`. Use `--level 1` instead. |
| `removed` | Remove | Remove support for Python 3.11. |
| `fixed` | Fix | Fix reading `slimify.toml` on Windows. |
| `security` | Fix | Fix writing files outside the output folder. |

It ends with a period and has at most 250 characters.

### What belongs where

Ask who needs to know it, and when.

| Place | What it holds |
| --- | --- |
| Commit | Why this step was made, for someone who traces a line of code later |
| Pull request description | The whole change, the alternatives you rejected, and how you tested it |
| Changelog entry | What users will notice, in their words. Internal work stays out |
| Documentation, first part | How to use slimify now |
| Documentation, part for contributors | How slimify works inside now |
| This guide | A rule that the next contributor has to follow. If a tool can check it, make it a check instead |
| [Design decisions](https://valentincalomme.github.io/slimify/contributing/decisions/) | A choice that shapes later work and is costly to reverse, such as "slimify only removes unnecessary files by default". Write it before you build |
| Code comment | A surprise that only matters at that line |

Commits and pull requests describe a moment. Documentation, this guide and specs have to stay true. When someone needs to know something without searching the history, move it to one of those.

## When a new Python comes out

1. In the `justfile`, add the version to `test-all`, change `newest`, and set `upcoming` to the next one.
2. Add it to the classifiers in `pyproject.toml`, and to the versions in `ci.yml` and `full-tests.yml` in `.github/workflows`. In `ci.yml`, macOS and Windows should test the new version instead of the one before it.

## Changelog

If people who use slimify will notice your change, describe it in the same pull request, with `just change added 12`. The title of the pull request decides whether that is required: `feat`, `fix`, `perf` and everything with an exclamation mark need an entry, and the other types don't. If you fix something that is not released yet, change the entry that describes it instead. That makes a small file in [changes](https://github.com/valentincalomme/slimify/tree/main/changes), so two pull requests never change the same lines. [towncrier](https://towncrier.readthedocs.io) puts them together at a release.

You can also write the file by hand, without installing anything: `changes/12.added.md`, with one line in [this format](#changelog-entries).

`just changes` shows what the changelog will say. That text becomes the release notes on GitHub, and the [changelog page](https://valentincalomme.github.io/slimify/changelog/) of the documentation.

## Releasing

`main` is the only long-lived branch. **A release is a pull request that changes the version, and merging it publishes that version.** Merging any other pull request publishes nothing.

1. On a branch, run `just release 0.2.0`. [bump-my-version](https://callowayproject.github.io/bump-my-version/) sets the version, also in the examples for the action and the hook, and towncrier moves the files in `changes` into `CHANGELOG.md`. Read the changelog once more, and put the most important changes first.
2. Open a pull request called `chore: release 0.2.0`, with nothing else in it.
3. Merge it when CI is green. A version on PyPI can be hidden, but never replaced.

The `release` workflow does the rest. It runs CI, publishes to PyPI, and then makes the tag and the GitHub release. It stops if the version already has a tag, or has no release notes.

If it fails before PyPI, the version number is still free. Merge a fix, open the [release workflow](https://github.com/valentincalomme/slimify/actions/workflows/release.yml), and press **Run workflow**. If it fails after PyPI, re-run only the failed job.

Before 1.0, a new middle number (0.2.0) can break things, and a new last number (0.1.1) only fixes them. From 1.0 on, only a new first number breaks things.

To let people try a version first, release `0.2.0rc0` in the same way. `pip install slimify` ignores it. Its changes stay in `changes` until `0.2.0` itself.

To see what a release would look like, run `just release 0.2.0`, `just build` and `just notes 0.2.0`, and then `git restore --staged --worktree .` to undo it. Commit your own work first.

### How publishing is set up

PyPI trusts one workflow, `release.yml` in `valentincalomme/slimify`, with the environment `pypi`. No token is stored anywhere. If the repository or the workflow gets another name, change it in the [publishing settings on PyPI](https://pypi.org/manage/project/slimify/settings/publishing/).

If the environment has a required reviewer, a release waits for their approval before it goes to PyPI.
