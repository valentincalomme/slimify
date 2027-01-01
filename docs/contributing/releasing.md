# Release a version

`main` is the only long-lived branch. **A release is a pull request that changes the version, and merging it publishes that version.** Merging any other pull request publishes nothing.

1. On a branch, run `just release 0.2.0`. [bump-my-version](https://callowayproject.github.io/bump-my-version/) sets the version, also in the examples for the action and the hook, each entry gets the number of its pull request, and towncrier moves the files in `changes` into `CHANGELOG.md`. Read the changelog once more, and put the most important changes first.
2. Open a pull request called `chore: release 0.2.0`, with nothing else in it.
3. Merge it when CI is green. A version on PyPI can be hidden, but never replaced.
4. After a final version, [show it on the GitHub Marketplace](#show-it-on-the-github-marketplace).

The `release` workflow does the rest. It runs the same checks as a pull request, every test on every system and version of Python, and the property tests with new examples. Then it publishes to PyPI, makes the tag and the GitHub release, and publishes [the documentation of that version](documentation.md#what-gets-published). It stops if the version already has a tag, or has no release notes.

The wheel on PyPI is slimmed by slimify itself, with the settings in `pyproject.toml`. `just build` does that, and fails if the small wheel doesn't work or still has comments. The original stays in `built`, and what gets published is in `dist`. The source distribution is not changed.

If it fails before PyPI, the version number is still free. Merge a fix, open the [release workflow](https://github.com/valentincalomme/slimify/actions/workflows/release.yml), and press **Run workflow**. If it fails after PyPI, re-run only the failed job.

Before 1.0, a new middle number (0.2.0) can break things, and a new last number (0.1.1) only fixes them. From 1.0 on, only a new first number breaks things.

To let people try a version first, release `0.2.0rc0` in the same way. `pip install slimify` ignores it. It gets its own part in the changelog, with what is new since the version before it. The changelog of `0.2.0` itself then only has what came after the last trial version, and its release notes on GitHub repeat the parts of the trial versions.

To see what a release would look like, run `just release 0.2.0`, `just build` and `just notes 0.2.0`, and then `git restore --staged --worktree .` to undo it. Commit your own work first.

## Show it on the GitHub Marketplace

The Marketplace lists the action, one version at a time. GitHub has no command or API for that, so the owner of the repository does it by hand, after each final version:

1. Open the run of the `release` workflow, and follow the link in its notice. It opens the form to edit the release.
2. Make sure that **Publish this Action to the GitHub Marketplace** is ticked. GitHub may have ticked it already. The first time, also choose the categories.
3. Press **Update release**. If GitHub asks you to confirm who you are, check afterwards that the change was saved. It can take a few minutes before the Marketplace shows the version.

If you skip this, nothing breaks. The action works with every tag, and the Marketplace keeps showing the version before it. Leave trial versions out, so that nobody finds one there by accident.

The Marketplace shows `README.md`, and the name, description and icon in `action.yml`. It takes them from the tag, so a change only shows up with the next version.

## How publishing is set up

PyPI trusts one workflow, `release.yml` in `valentincalomme/slimify`, with the environment `pypi`. No token is stored anywhere. If the repository or the workflow gets another name, change it in the [publishing settings on PyPI](https://pypi.org/manage/project/slimify/settings/publishing/).

If the environment has a required reviewer, a release waits for their approval before it goes to PyPI.

## When a new Python comes out

Add it to the classifiers in `pyproject.toml`, and run `just test tests/test_in_sync.py`. The tests fail for each other place that has to change: the `justfile`, `ci.yml` and `full-tests.yml`.
