# Changes for the next release

Each file here is one line of the next changelog. If people who use slimify will notice your change, add a file in the same pull request:

```bash
just change added
```

Or write a file such as `+badge.added.md` by hand, which needs no tools. The name starts with a plus and any word. The file holds one line, which starts with a fixed word such as "Add" and ends with a period. [The contributing guide](../docs/contributing/pull-requests.md#changelog-entries) has the format for each kind of change, and `just lint` checks it.

The second word is `added`, `changed`, `deprecated`, `removed`, `fixed` or `security`. You don't need the number of your pull request. `just release` looks it up, so that the changelog links to it.

Say what changed for the people who use slimify, not what you did in the code. `just changes` shows what the changelog will look like.

`just release` moves all of it into `CHANGELOG.md` and removes the files.
