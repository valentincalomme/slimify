---
render_macros: true
---

# Solve problems

[Messages](../reference/messages.md) explains every error and warning that slimify prints. This page is for the rest.

## See what slimify did

Add `--verbose` to any command, or `-v` for short:

```console
$ slimify inspect dist/*.whl --dependencies --verbose
```

This prints a log to stderr, so the report itself and `--json` stay the same. The log shows:

- the versions of slimify and Python, and the directory that slimify runs in
- where each setting comes from, with its value
- each program that slimify starts, such as pip or your build tool, with everything that it printed and how long it took
- the traceback of every module that `verify` and `diagnose` can't import
- why a file with the name of a test or an example stays
- where in slimify an error comes from

Where you can't add an option, set the variable `SLIMIFY_VERBOSE=1`. `0`, `false` or nothing turns it off:

| Where | How to see the log |
| --- | --- |
| [GitHub Action](action.md) | Run the failed job again with "Enable debug logging", or set `SLIMIFY_VERBOSE: 1` under `env` |
| Git hook | `SLIMIFY_VERBOSE=1 git push` |

Read the log before you share it. Slimify hides user names and passwords in web addresses, but the log also has the names of your files and whatever other programs printed.

## A setting seems to do nothing

Run `slimify config` in the same directory, with the same options. It shows [every setting with the place that it comes from](../reference/configuration.md#see-which-settings-are-used). If your settings are in a file with another name or in another place, add `--config FILE`. It also shows which values lost, and warns when a settings file is ignored because [another one comes first](../reference/configuration.md#in-a-file).

If slimify warns that a pattern "matches no file in the package", compare it with the paths that `slimify inspect --all` or `unzip -l` shows. Patterns are for the path once installed, so `src/greetings/core.py` in your repository is `greetings/core.py` here.

Without any settings, everything is a default. This is slimify in an empty directory:

{{ run_on_itself("slimify config") }}

## A file that should go is still there

`slimify inspect` says "Not counted" when a file has the name of a test or an example, but your package seems to use it. There are two common reasons:

- Your code imports it, or something that is imported does.
- Your code has a string with its name, such as `open("README.md")`.

Run `slimify inspect --json` to see which files these are, under `in_use`. With `--verbose`, the log says why each of them stays. If you are sure that a file can go, name it with `--remove`. That wins over what slimify finds. If nobody needs such a file in any package, [tell us](../contributing/issues.md), so that slimify can learn it.

## A file that has to stay is gone

Name it with `--keep`, or with [`keep` in your settings](../reference/configuration.md). This happens when only other packages use the file, or when your code puts its name together while running.

If slimify removed a file that a package clearly uses, that is a bug. Please [report it](../contributing/issues.md) with the name of the package. There is a form for wrong files.

## The package breaks after slimming

This almost always comes from docstrings. [`slimify diagnose`](diagnose.md) finds the ones that are needed, and shows the line that needs them. If the package also breaks without `--docstrings`, please [report it](#report-a-bug).

## A module is left unchanged

The report then says "Left 1 file unchanged, to be safe", with a reason. The most common one is that the module uses newer syntax than the Python that runs slimify can read. Run slimify with the newest Python that you support.

## A setting is not understood

The message names the option, variable or key, and what you can use instead:

```console
--8<-- "tests/usage/problem_setting.console"
```

Sizes are in units of 1000, as on PyPI:

```console
--8<-- "tests/usage/problem_size.console"
```

## It is not a readable wheel

Slimify only reads wheels. A source distribution ends in `.tar.gz` and has a different purpose, so leave it as it is:

```console
--8<-- "tests/usage/problem_wheel.console"
```

If the file does end in `.whl`, it is damaged. Build or download it again.

## The wheel is signed

A wheel with a signature inside can't be changed without breaking that signature. Slim the wheel first, and sign it after that.

## Dependencies can't be found

`--dependencies`, `--package`, `--max-total-size` and `slim --verify` ask pip to look up packages, and slimify shows what pip says. Add `--verbose` to see which index pip asked and what it found there. Check these:

- pip or uv is installed.
- pip can reach your package index. Slimify uses the index that pip is set up for, unless you [set another one](private-index.md).
- The password is right, if your index needs one. "401 Error" means that it isn't, or that pip didn't find any.
- Every dependency has a wheel for your system. Slimify doesn't build packages, because that would run their code.

## Slimify says that it has a bug

Then something happened that slimify didn't expect. It prints where that was, and exits with 2, so it never looks as if your wheel failed a check. Please [report it](#report-a-bug) with what it printed.

## Report a bug

If the bug could help someone do harm, [report it privately](https://github.com/valentincalomme/slimify/security/policy) instead of in an issue.

Look for your problem in the [issues](https://github.com/valentincalomme/slimify/issues) first. If it isn't there, open a new one. The form asks for:

- the command, and everything that it prints with `--verbose`
- the output of `slimify config` with the same options, which holds your settings and the versions of slimify, Python and zlib
- the wheel, the name of the package or a small example, or that you can't share any of these

The same wheel, settings and versions give the same result, so with all of these someone else can see what you see. If `slimify config` fails too, its message is what the form needs.

Everyone can read an issue. Read what you paste first, because settings and logs can have the names of files that you keep private.
