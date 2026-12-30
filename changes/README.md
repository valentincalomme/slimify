# Changes for the next release

Each file here is one line of the next changelog. If people who use slimify will notice your change, add a file in the same pull request:

```bash
just change added 12
```

Or write `12.added.md` by hand, which needs no tools. It holds one line, which starts with a fixed word such as "Add" and ends with a period. [The contributing guide](../docs/contributing/pull-requests.md#changelog-entries) has the format for each kind of change, and `just lint` checks it.

12 is the number of the pull request. The other word is `added`, `changed`, `deprecated`, `removed`, `fixed` or `security`. If you don't know the number yet, leave it out of the command, or start the name of the file with a plus and any word, such as `+badge.added.md`.

Say what changed for the people who use slimify, not what you did in the code. `just changes` shows what the changelog will look like.

`just release` moves all of it into `CHANGELOG.md` and removes the files.
