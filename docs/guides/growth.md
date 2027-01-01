---
render_macros: true
---

# See why a wheel grew

`slimify compare` takes an old and a new wheel, and shows what takes more or less space than before.

=== "Recording"

    {{ recording("compare", "A terminal, where slimify compare shows which files made the new wheel larger") }}

=== "Text"

    ```console
    --8<-- "tests/usage/compare.console"
    ```

- Sizes are of the download, so after compression. The kinds are those of [`slimify inspect`](makeup.md#how-to-read-it).
- The largest differences come first, whether something grew or shrank. What kept its size is left out.
- A file that moved is in the list twice, as new and as removed.

This only looks at sizes. To find out whether two wheels still do the same, [compare them with `slimify verify`](verify.md).

## Before a release

You don't need to have the wheels. `--package` downloads the old one, and `--build` builds the new one from the project in the current directory. With the name of your own package, this shows what your next release adds:

```bash
slimify compare --package greetings --build
```

- `--package greetings` is the latest release, and `--package greetings==1.0` a certain one. Trial releases such as `1.1rc1` only count if you name them.
- If a release has a wheel for each system, you get the one for the computer that you use. Compare it with a new wheel for the same system and version of Python.
- If you slim your releases, give the slimmed new wheel instead of `--build`. Otherwise everything that slimming removes counts as growth.
- The packages come from the index that pip is set up for, or from [a private index](private-index.md) that you choose.

## On slimify itself

This is what slimming slimify's own wheel changes:

{{ run_on_itself("slimify slim dist/*.whl -o slimmed --comments all --docstrings all", "slimify compare dist/*.whl slimmed/*.whl") }}

## See all releases at once

[`slimify history`](history.md) charts the size of every release, so that you see which ones to compare.

## Stop growth

The exit code is 0, also when the wheel grew. To make a build fail, [set a limit](limits.md). For a rule of your own, `--json` prints the exact sizes, with `growth` in bytes and `growth_percent`.
