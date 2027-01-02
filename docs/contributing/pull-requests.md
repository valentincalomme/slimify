# Commits and pull requests

A pull request makes one change that you can describe in one sentence. If its title needs the word "and", it is probably two. Start each one from `main`, not from another open pull request.

## The format of commits and titles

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

`just install` adds a git hook that checks each message when you commit. A pull request checks its title and all its commits. [Commitizen](https://commitizen-tools.github.io/commitizen/) does this, with a pattern in `.config/commitizen.toml`. Messages that git writes for a merge or a revert are fine as they are.

If a commit fails the check, `just check-commits` shows which one. Change the last message with `git commit --amend`, or older ones with `git rebase -i origin/main`, and push with `--force-with-lease`.

## Describe the change for users

If people who use slimify will notice your change, describe it in the same pull request, with `just change added`. The title of the pull request decides whether that is required: `feat`, `fix`, `perf` and everything with an exclamation mark need an entry, and the other types don't. If you fix something that is not released yet, change the entry that describes it instead. That makes a small file in [changes](https://github.com/valentincalomme/slimify/tree/main/changes), so two pull requests never change the same lines. [towncrier](https://towncrier.readthedocs.io) puts them together at a release.

You can also write the file by hand, without installing anything: `changes/+badge.added.md`, with one line in [this format](#changelog-entries).

`just changes` shows what the changelog will say. That text becomes the release notes on GitHub, and the [changelog page](../changelog.md) of the documentation.

### Changelog entries

An entry is a file in `changes` with one line of text. Its name has a plus, any word, and the kind of change, as in `+badge.added.md`. You don't need the number of the pull request. `just release` takes it from the squashed commit that added the file, and then the changelog links to it. `just lint` checks these rules, with patterns in `.pre-commit-config.yaml`:

| Kind | Starts with | Example |
| --- | --- | --- |
| `added` | Add | Add `slimify badge`, which makes a badge with the percentage saved. |
| `changed` | Any verb | Show sizes in kB instead of KiB. |
| `deprecated` | Deprecate | Deprecate `--fast`. Use `--level 1` instead. |
| `removed` | Remove | Remove support for Python 3.11. |
| `fixed` | Fix | Fix reading `slimify.toml` on Windows. |
| `security` | Fix | Fix writing files outside the output folder. |

It ends with a period and has at most 250 characters.

## What belongs where

Ask who needs to know it, and when.

| Place | What it holds |
| --- | --- |
| Commit | Why this step was made, for someone who traces a line of code later |
| Pull request description | The whole change, the alternatives you rejected, and how you tested it |
| Changelog entry | What users will notice, in their words. Internal work stays out |
| Documentation for users | How to use slimify now |
| [How it is built](architecture.md) | How slimify works inside now |
| This part of the documentation | A rule that the next contributor has to follow. If a tool can check it, make it a check instead |
| [Design decisions](decisions.md) | A choice that shapes later work and is costly to reverse, such as "slimify only removes what nobody can use by default". Write it before you build |
| Code comment | The reason for a line that someone could "improve" by mistake. If a page here has the reason, give its full address instead of the reason, so that `just links` notices when it is gone |

Commits and pull requests describe a moment. Documentation has to stay true. When someone needs to know something without searching the history, move it there.
