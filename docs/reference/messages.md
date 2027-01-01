# Messages

Search this page for what slimify printed. A `…` stands for a part that is different each time, such as the name of a file. If this doesn't help, [solve problems](../guides/problems.md) shows how to see more of what happened.

Unless the text says otherwise, the exit code is 2 and nothing was written for that wheel. If you give several wheels, slimify goes on with the others, and still exits with 2 at the end.

## Files and wheels

| Message | What to do |
| --- | --- |
| `not a readable wheel` | The file is not a zip file, is damaged, or is protected with a password. Give a file that ends in `.whl`, or [build or download it again](../guides/problems.md#it-is-not-a-readable-wheel) |
| `not a wheel: it has no .dist-info directory` | It is a zip file, but not a wheel. Every wheel has a directory with metadata |
| `not a wheel: it needs one RECORD file` | The list of files is missing, or there are two. Slimify has to update that list. Build the wheel again |
| `not a wheel: it has a file without a name` | Something went wrong while it was built. Build the wheel again |
| `the wheel is signed, and changing it would break the signature` | [Slim it first](../guides/problems.md#the-wheel-is-signed), and sign it after that |
| `the output would replace it, use --in-place if you want that` | `slimify slim -o` got the directory that the wheel is in. Choose another one, or use `--in-place` |
| `the output would replace the wheel, choose another directory` | `slimify diagnose -o` got the directory that the wheel is in |
| `was not written by slimify, so nothing was changed` | [`slimify skill`](../guides/agents.md) found instructions that you wrote, or a link to those in the package. Move or delete them to get those of slimify |

An error of your system, such as "No such file or directory", has the name of the file in front. If that is a pattern, such as `dist/*.whl`, then no file matches it.

## Options that don't fit together

| Message | What to do |
| --- | --- |
| `give the wheels to look at, or --build to build one` | `slimify inspect` and `slimify check` need exactly one of these: wheels, or `--build` |
| `or --package to download one` | `slimify inspect` can also download a wheel. Choose one of the three |
| `give an old and a new wheel. --package can download the old one, and --build can build the new one` | `slimify compare` needs two wheels, and each of these options takes the place of one |
| `matches … files, choose one wheel` | `compare`, `verify`, `diagnose` and `badge` need to know which wheel you mean, and the pattern fits several. Write out the name, or empty `dist` before you build |
| `--extras only makes sense with` | Add `--dependencies` to `slimify inspect`, or set `max-total-size` for `slimify check`. Without those, no dependencies are counted |
| `--command only makes sense with --verify` | Add `--verify` to `slimify slim` |

## Settings

The place comes first: the option, the variable, or the file with the key.

| Message | What to do |
| --- | --- |
| `unknown setting …, use` | There is no such key. The message lists [all of them](configuration.md#all-settings) |
| `is not one of` | There is no such value. The message lists what you can use, and [Slim a wheel](../guides/slimming.md) explains each |
| `is not one of …, or a pattern that starts with #` | The same for comments, where you can also use [a pattern of your own](../guides/slimming.md#comments) |
| `expected a list of strings, not` | Write a list, such as `keep = ["greetings/tests/*"]`. For `keep` and `remove` that is also needed if there is only one |
| `expected a size, not` | Write [a size](configuration.md#sizes), such as `"500kB"` |
| `is not a size, use for example 500kB or 2MB` | Slimify knows [these units](configuration.md#sizes) |
| `expected an address, such as https://example.org/simple` | An address for `index-url` starts with `https://`, `http://` or `file://` |
| `leave the password out of this file, and set SLIMIFY_… to the address with the password` | A file with settings is easily shared by mistake. [Use the variable](../guides/private-index.md#keep-the-password-out-of-the-file) |
| `tool.slimify is not a table` | Write `[tool.slimify]` on a line of its own, and the settings below it |
| `expected a list of tables, not` | Start each override with `[[overrides]]`, or `[[tool.slimify.overrides]]` in `pyproject.toml` |
| `it needs files, and one of` | An override says for which files it is, and changes at least one setting. See [settings for some files](../guides/slimming.md#settings-for-some-files) |
| `files: expected a list of strings, not` | `files` of an override takes a pattern, or a list of them |

A file that isn't valid TOML gives an error too, with the line and column.

## Warnings

These don't change the exit code.

| Message | What to do |
| --- | --- |
| `matches no file in the package (from …)` | Often this is a typing mistake in a pattern. [Compare it with the paths in the wheel](../guides/problems.md#a-setting-seems-to-do-nothing) |
| `settings come from …, so these are ignored` | There are several files with settings, and slimify [uses only the first](configuration.md#in-a-file). Move everything to one file |

## Modules that stay as they are

`slimify slim` prints these behind the name of a module, below "Left 1 file unchanged, to be safe". The wheel is written, and the exit code doesn't change.

| Reason | What to do |
| --- | --- |
| `this Python version can't parse it` | The module has newer syntax than the Python that runs slimify, or it isn't valid Python, such as a template, or its encoding is wrong. Run slimify with the newest Python that you support |
| `it can't be read` | The code is nested too deeply, for example. The message says what went wrong |
| `it has old Mac line endings` | Save the file with the line endings of Linux or Windows |
| `the result would not be the same program` | Slimify [checks its own work](../guides/safety.md#for-each-module), and this module failed the check. Please [report it](../guides/problems.md#report-a-bug) |
| `the result would not be the expected program` | The same, for [`code`](../guides/slimming.md#parts-of-the-code) |

`slimify check --forbid-comments` lists modules that it can't read below "This Python version can't read", and exits with 1.

## Building and downloading

These are also the messages of [the hook for Hatchling](../guides/hatch.md) and [the GitHub Action](../guides/action.md).

| Message | What to do |
| --- | --- |
| `--build needs a tool to build with, install build or uv` | Install [build](https://pypi.org/project/build/) next to slimify, or uv |
| `the wheel could not be built` | What your build tool printed is below it. Try `python -m build` or `uv build` without slimify first |
| `looking up packages needs pip or uv, install one of them` | Some options [ask pip](../guides/problems.md#dependencies-cant-be-found) |
| `put … in [tool.slimify] instead` | The table of the hook for Hatchling has a setting for slimify. It would do nothing there, so [move it](../guides/hatch.md#turn-it-on) |
| `the wheel could not be slimmed` | The hook stopped the build. The reason is above this message |
| `verify compares the smaller wheels with the originals, so it needs output too.` | Give the action an `output` |
| `verify has to be true or false.` | The input `verify` of the action has another value |
| `pip can't find what is needed` | What pip said is below it. [Check these things](../guides/problems.md#dependencies-cant-be-found) |
| `is not the name of a package, use for example rich` | `--package` takes a name, with a version if you like, such as `rich==15.0.0` or `rich<15`. It doesn't take a path or an address |
| `is not a number of releases, use for example 10` | `--limit` of `slimify history` takes a whole number, from 1 |
| `the chart is an SVG image, so end its name in .svg, not` | `slimify history -o` can't make another kind of image. Browsers and most editors can turn an SVG into one |
| `no release of … has a wheel for this system` | The package only has source distributions, or wheels for other systems. `slimify history` needs a wheel |
| `no release can be measured` | None of the wheels can be read or slimmed. Behind it is the version of the last one, with [the reason](#files-and-wheels) |
| `the index has no such page` | There is no package with this name in the index. The address shows where slimify looked |
| `the index asks for a password, set SLIMIFY_INDEX_URL to the address with the password` | `slimify history` only finds [a password in the address](../guides/private-index.md#keep-the-password-out-of-the-file) |
| `the index gave an error` | The server has a problem. Try again later |
| `the index can't be reached` | Check your connection and [the address of the index](../guides/private-index.md#set-the-address) |
| `the index doesn't list its files as JSON, so there are no dates` | `slimify history` needs an index that supports [the JSON format](https://packaging.python.org/en/latest/specifications/simple-repository-api/), as PyPI does |
| `is not on a server, which the releases have to be` | `slimify history` can't use an index in a folder, or files outside a server |
| `the wheel has no extra called` | Check the names for `--extras` with those under `[project.optional-dependencies]` |

`slimify check` prints "Not among the dependencies here" when a name in `include-dependencies` or `exclude-dependencies` isn't a dependency of the wheel. It may be a typing mistake, or a package that is only needed on another system. This doesn't change the exit code.

## Comparing wheels

| Message | What to do |
| --- | --- |
| `nothing could be compared, are the dependencies installed?` | No module of the original wheel can be imported. Install what the package needs next to slimify, or use [`slimify slim --verify`](../guides/verify.md#while-you-slim), which does that for you |
| `nothing could be compared, so it was not written` | The same for `slimify slim --verify`. The wheel may be for another system or version of Python. `--verbose` shows why each import failed |
| `no module can be imported, are the dependencies installed?` | The same for `slimify diagnose` |
| `Python could not be started to import the modules` | Something is wrong with the Python that runs slimify. `--verbose` shows what it printed |
| `the command already fails with the original wheel` | The smaller wheel is not to blame. [Make the command work first](../guides/verify.md#when-the-command-says-nothing) |
| `the command also succeeds when every module of the wheel is broken, so it doesn't use the wheel; does it find the source first?` | Your tests [use your source directory](../guides/verify.md#when-the-command-says-nothing) instead of the wheel |

The next ones are differences between the two wheels, so the exit code is 1. `slimify diagnose` shows them too, as the problem.

| Difference | What it means |
| --- | --- |
| `lost` | The module can be imported, but these names are no longer in it |
| `stopped the Python process` | The import crashed Python, or ended it |
| `did not finish` | The import was still running [after five minutes](../guides/verify.md#what-counts-as-a-difference) |

Any other text is the error that the import gave.

## A bug in slimify

| Message | What to do |
| --- | --- |
| `unexpected …, which is a bug in slimify. Please report it at … with what is printed here.` | [Report it](../guides/problems.md#report-a-bug), because this should never happen |
