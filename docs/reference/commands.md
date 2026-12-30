# Command reference

Every command takes `--help`. `slimify --version` shows the version. You can use a pattern such as `dist/*.whl` for wheels, also on Windows.

The exit code is 0 when a command succeeds and 2 when something is wrong, such as a file that can't be read. `check` and `verify` use 1 when a wheel fails.

## `slimify inspect`

Show what wheels are made of, list the unnecessary files, and estimate the savings. The exit code is 0, also when files are found.

`slimify inspect [options] WHEEL...`

| Option | Meaning |
| --- | --- |
| `--build` | build the wheel of the project in the current directory, and use that |
| `--package NAME` | download the wheel of a package such as `rich` or `rich==15.0.0`, and use that |
| `--dependencies` | show how much is downloaded along with each wheel, and because of which dependency |
| `--extras NAMES` | count the dependencies of these extras too |
| `--markdown` | print what the wheels are made of as Markdown tables |
| `--keep PATTERN` | leave these files alone, can be repeated |
| `--remove PATTERN` | count these files too, can be repeated |
| `--config FILE` | read settings from this file |
| `--all` | list every file, not only the 10 largest of each kind |
| `--json` | print the full report as JSON |

## `slimify slim`

Write smaller copies of wheels, under the same names.

`slimify slim [options] WHEEL...`

One of `-o`, `--in-place` and `--dry-run` is needed.

| Option | Meaning |
| --- | --- |
| `-o DIRECTORY`, `--output DIRECTORY` | where to write the new wheels |
| `--in-place` | replace the wheels |
| `--dry-run` | show what would change, without writing anything |
| `--comments KINDS` | comments to remove: `directives`, `todos`, `all`, or patterns |
| `--docstrings PARTS` | parts of docstrings to remove: `sections`, `doctests`, `details` or `all`, if you like with a [scope](../guides/slimming.md#choose-whose-docstrings) as in `private:all` |
| `--keep PATTERN` | leave these files alone, can be repeated |
| `--remove PATTERN` | remove these files too, can be repeated |
| `--config FILE` | read settings from this file |
| `--all` | list every file |
| `--json` | print the full report as JSON |

## `slimify check`

Exit with 1 if a wheel holds unnecessary files, or is too large, by itself or with its dependencies.

`slimify check [options] WHEEL...`

| Option | Meaning |
| --- | --- |
| `--build` | build the wheel of the project in the current directory, and use that |
| `--max-size SIZE` | the largest size allowed, such as `500kB` or `2MB` |
| `--max-total-size SIZE` | the largest size allowed for the wheel and its dependencies together |
| `--include-dependencies NAMES` | count only these for the total, with everything that they need |
| `--exclude-dependencies NAMES` | don't count these for the total, nor what only they need |
| `--extras NAMES` | count the dependencies of these extras too |
| `--keep PATTERN` | allow these files, can be repeated |
| `--remove PATTERN` | don't allow these files either, can be repeated |
| `--config FILE` | read settings from this file |

## `slimify verify`

Import every module that both wheels have, and exit with 1 if one stops working or loses a name. This runs the code of the package.

`slimify verify BEFORE AFTER`

It has no options.

## `slimify diagnose`

Remove what the settings ask for, search for the docstrings and files that the package breaks without, and show what needs them. This runs the code of the package. The exit code is 0, also when something is needed.

`slimify diagnose [options] WHEEL`

| Option | Meaning |
| --- | --- |
| `--command COMMAND` | a command that has to succeed too, such as `pytest -x` |
| `-o DIRECTORY`, `--output DIRECTORY` | write the wheel without everything that it doesn't need |
| `--comments KINDS` | comments to remove: `directives`, `todos`, `all`, or patterns |
| `--docstrings PARTS` | parts of docstrings to remove: `sections`, `doctests`, `details` or `all`, if you like with a [scope](../guides/slimming.md#choose-whose-docstrings) as in `private:all` |
| `--keep PATTERN` | leave these files alone, can be repeated |
| `--remove PATTERN` | remove these files too, can be repeated |
| `--config FILE` | read settings from this file |
| `--all` | list everything, and show long messages in full |
| `--json` | print the full report as JSON |

## `slimify badge`

Print a badge that shows how much smaller a wheel is.

`slimify badge [options] WHEEL [SLIMMED]`

Without the slimmed wheel, slimify works out its size with your settings.

| Option | Meaning |
| --- | --- |
| `--format FORMAT` | `markdown` (default) or `json` |
| `-o FILE`, `--output FILE` | write the badge to a file |
| `--comments KINDS` | comments to remove: `directives`, `todos`, `all`, or patterns |
| `--docstrings PARTS` | parts of docstrings to remove: `sections`, `doctests`, `details` or `all`, if you like with a [scope](../guides/slimming.md#choose-whose-docstrings) as in `private:all` |
| `--keep PATTERN` | leave these files alone, can be repeated |
| `--remove PATTERN` | remove these files too, can be repeated |
| `--config FILE` | read settings from this file |
