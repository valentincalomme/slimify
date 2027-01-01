# Write documentation

The site is built with [Zensical](https://zensical.org) from the Markdown files in `docs`, and `zensical.toml` has its settings. `just serve-docs` shows it while you write.

## Examples in the documentation

What slimify prints or writes is never copied into a page, because a copy gets old. The example is a file in `tests/usage`, and the page includes it:

````markdown
```console
;--8<-- "tests/usage/slim.console"
```
````

| Kind | What the tests do with it |
| --- | --- |
| `.console` | Run each command that starts with `$`, and compare the output |
| `.toml` | Load it as settings, or build with it |
| `.txt` in `code/` | Compare it with what slimify makes of `original.txt` |
| `.yml` | Check that the action has the inputs in it |
| Python between `[start:name]` and `[end:name]` | Run it as part of a test |

Sizes may differ by 5% or a few bytes, because the library that compresses differs between systems.

After a change in what slimify prints, let the tests write the new output. Then read the difference as if someone else had made it, because this accepts whatever slimify does now:

```bash
UPDATE_EXAMPLES=1 just test tests/usage
git diff tests/usage
```

The README is also shown on GitHub and PyPI, which can't include files. Its examples are copies, and a test fails when they differ from the files.

## What slimify does to itself

Guides also show each feature on slimify's own wheel and code. No file holds that output, because it changes with every commit. It is worked out each time the site is built, by these macros in `docs/commands.py`:

| Macro | What it shows |
| --- | --- |
| `run_on_itself("slimify inspect dist/*.whl")` | Commands with their output, for the wheel of slimify, and an image if they make one |
| `change_itself(comments="all")` | What a setting changes in a function of slimify. It picks the shortest one that fits |
| `measure_itself(comments="all")` | How much smaller a setting makes the wheel |

A page that uses them starts with `render_macros: true`, as the reference does. A command that fails also fails `just docs`, so CI finds it. Don't write numbers or names from the output in the text around it, because those do get old.

When you add a command, show it this way in its guide. A test fails if you forget. The examples in `tests/usage` are still needed, because they show what slimify itself doesn't have, such as tests in its wheel.

## Diagrams

Diagrams are written in [D2](https://d2lang.com), as a code block in the page:

````markdown
```d2
direction: down
wheel -> [inspect; slim]
```
````

`draw` in `docs/commands.py` turns each block into a drawing when the site is built, so no picture is stored in the repository. A mistake in a diagram fails `just docs`. With mise, D2 is downloaded the first time that you build the site, about 20 MB. Its version is in `.config/mise.docs.toml`. Without mise, [install D2 yourself](setup.md#on-your-own-system). On GitHub you only see the code of the diagram.

The colours come from `docs/assets/extra.css`, so that a diagram fits the site in light and dark mode. It only has the colours that our diagrams use now. If you use another kind of shape, look at it in both modes, and add its colours there.

## The reference

[Commands](../reference/commands.md) is made from the code each time the site is built. The commands, options and their descriptions are only in `build_parser` in `src/slimify/_options.py`, and `--help` shows the same texts. So to change the reference, change the code. The table with settings in [Configuration](../reference/configuration.md) takes its texts from the options with the same names.

The texts are Markdown in the reference and plain text in the terminal. Put values and names in backticks, which read well in both, and leave out links.

Both pages are templates for the layout, and `docs/commands.py` hands them the parser. Zensical fills them in with [macros](https://zensical.org/docs/compatibility/mkdocs/plugins/), which are only on for pages that ask for them. On GitHub you only see the templates. `just serve-docs` shows a change in `_options.py` after a restart.

The table of commands in [Set up the project](setup.md#commands) comes from the comments in the `justfile` in the same way, and the table in [Raise an issue](issues.md) from the forms in `.github/ISSUE_TEMPLATE`.

The table with inputs of [the GitHub Action](../guides/action.md#inputs) comes from `action.yml`, also in this way.

## Tests that guard the documentation

Tests also fail when the documentation is incomplete:

- a command or option without a description in the code
- a setting without an option of the same name
- a kind of comment or scope that isn't explained
- a module that is missing from [How slimify is built](architecture.md)
- a page that isn't in the navigation
- an example that no page shows
- a command that no guide shows on slimify itself
- a recording that no page shows, that types other commands than its example, or that is too low for the output

## Add a page

1. Decide who it is for. Someone who starts goes to `docs/start`, someone with a question to `docs/guides`, and someone who looks up a detail to `docs/reference`. How slimify works inside goes in `docs/contributing`.
2. Write the page, with its examples in `tests/usage`.
3. Add it to `nav` in `zensical.toml`, and to the `index.md` of its folder.
4. Look at it with `just serve-docs`, and run `just docs`, which fails on broken links.

## What gets published

The site has the documentation of two versions:

| Address | Version |
| --- | --- |
| [`/slimify/`](https://valentincalomme.github.io/slimify/) | The last release. Trial versions only count until there is a final one |
| [`/slimify/dev/`](https://valentincalomme.github.io/slimify/dev/) | `main`, with a banner that says so |

The `deploy-docs` workflow builds both, at each push to `main` and after each release. So a change shows up in `dev` at once, and at the main address when it is released. That also goes for a correction in the text. If one can't wait, release a new version.

A page that is new on `main` already has its later address too, with the same banner. This way, a link to it works before the release. No page of the last release links to it.

Link to the main address, except in texts for contributors, such as `CONTRIBUTING.md`. They work on `main`, so they need `dev`.

To see the banner, run `MIKE_DOCS_VERSION=dev just docs` and open `site/index.html`. The banner is in `.config/theme/main.html`. A pull request that changes the workflow also builds the whole site, which you find under "Artifacts" in its run.

## The study of popular packages

[What popular packages could save](../guides/study.md) shows measurements of one day, with the date. Nothing repeats them on a schedule, because the page is right about that day and a job would be more to maintain.

To measure again, use `just study`. It looks up which packages have the most downloads, downloads their newest wheels, slims each of them in four ways, and writes the sizes to `docs/study.json`. Every table, total and name on the page is worked out from that file, so you don't have to change the text. Do read the page afterwards, to see if its conclusions still make sense.

## What has to be documented

Everything that someone can run into. These fail a test if you forget them:

| What you add | Where it has to be |
| --- | --- |
| An option | In a guide. The reference gets it by itself |
| An error, a warning, or a reason to leave a module alone | [Messages](../reference/messages.md), with what to do about it. Put the text in a variable called `msg`, because that is how the test finds it |
| A list of names, such as files or decorators | [What slimify recognizes](../reference/recognized.md). A new name in a list shows up by itself |
| A command | In the table of [the instructions for coding agents](../guides/agents.md), which are in `src/slimify/.agents`. The tests run each command there |
| A public module | [The Python reference](../reference/api.md). Its functions, classes and fields come from the docstrings, with [mkdocstrings](https://mkdocstrings.github.io) |
| A public function | An example in `tests/usage/test_api.py` |

No test can tell whether the text is good, or whether a special case in the code needs a line in a guide. Look for that when you review.

## Dead links

`just links` builds the site and opens every link in it, in the README, in `CONTRIBUTING.md`, in `.github/SECURITY.md` and in the comments of the code, with [lychee](https://lychee.cli.rs). Links to a heading fail too when the heading is gone. Links in code blocks are left out, because they are often made up.

The `links` workflow does the same each time the documentation is published, and every Monday, because other sites change without us. When it finds a dead link, GitHub sends an email. The documentation is published anyway, so a site that is down for a moment never holds back a fix.

If a link works in a browser but not in the check, add it to `exclude` in `.config/lychee.toml`, with the reason.

## Recordings of the terminal

[VHS](https://github.com/charmbracelet/vhs) plays a script, which types commands in a real terminal, and makes a GIF of it. The scripts are in the repository, and the GIFs are not.

### In the guides

A guide shows an example from `tests/usage` as a recording in one tab, and as text in the other. The recording has the colours and the progress, and the text can be searched and copied. To add one for `tests/usage/badge.console`:

1. Write `docs/recordings/badge.tape`. Copy another one, and change the name of the GIF, the height, the commands, and the text that `Wait+Screen` looks for at the end of the output. A test fails if it is too low.

2. Show it in the guide, with a description for people who can't see it. The page needs `render_macros: true`.

    ```markdown
    === "Recording"

        {{ recording("badge", "A terminal, where slimify badge prints a badge") }}

    === "Text"

        (the example, as in the other guides)
    ```

Record what gains from it: colours, progress, or several steps. Output that people copy, such as a badge or settings, is better as text alone.

All recordings share two files, also the one of the README. `_look.tape` has the font and the colours. `_setup.tape` opens the shell in `tests/usage/shell.py`, where the files of every example are ready. To try an example in it yourself, use `uv run python -m tests.usage.shell`.

### At the top of the README

At the top of the README and the documentation is a recording of the terminal. Its script is `docs/demo.tape`. The `deploy-docs` workflow makes it from the last release when the documentation is published, and both show it from `https://valentincalomme.github.io/slimify/assets/demo.gif`. Until the next release, the workflow uses the same recording again. If a command in the script fails, nothing is published, and the site stays as it was.

### Look at the result

The `deploy-docs` workflow makes the recordings of the guides too, for the last release and for `main`, and uses them again until the code or a script changes.

When a pull request changes a `.tape` file, an example in `tests/usage` that ends in `.console`, or the modules with the text and colours, `_as_text` and `_terminal`, the `record` workflow makes a preview. Open the run under "Checks", and look at `demo.gif` and `recordings` under "Artifacts". So you don't need VHS yourself. You can also start the [workflow](https://github.com/valentincalomme/slimify/actions/workflows/record.yml) by hand on your branch.

To try out a script, use `just record`, and look in `site/assets`. `just docs` empties that folder, so build the site first if you want to see both. The first time, [mise](https://mise.jdx.dev) downloads VHS, ffmpeg and the font, about 70 MB. `mise install` leaves them out, because few people need them. The versions are in `.config/mise.record.toml`, and the workflows use the same ones. On macOS and Windows, VHS only finds fonts that are installed on the system, so install [JetBrains Mono](https://www.jetbrains.com/lp/mono/) yourself there. Without it, the recording has another font.

## Files that a tool makes

A file that a tool can make again is not in the repository. The tool writes it to `site`, and the `deploy-docs` workflow publishes it from there. Git ignores that folder, and a git hook, which CI runs too, refuses every file that `.gitignore` leaves out, even after `git add --force`.

| File | Made from |
| --- | --- |
| The pages, with the reference and the diagrams | `docs`, and the code of slimify |
| `badge.json`, for the badge in the README | The wheel of slimify |
| `assets/demo.gif`, and the GIFs in `assets/recordings` | `docs/demo.tape`, and the scripts in `docs/recordings` |
| `assets/size.svg`, for the chart in the README | The releases of joblib on PyPI. Its lines are far apart, while slimify's own releases are slimmed already |

To add one, write it to `site` in `just docs`, or in a recipe of its own if it needs a large download, as the recording does. Run that recipe in `deploy-docs.yml`. Outside the site, use the address where it is published.

A few files are made by a tool and are in the repository anyway, because something reads them there:

| File | Why it is there | What keeps it right |
| --- | --- | --- |
| `uv.lock` and the `.lock` files of mise | Everyone gets the same versions of the tools | CI fails if `uv.lock` doesn't fit `pyproject.toml` |
| Examples in `tests/usage` | The tests compare them with the real output, and a pull request shows what changes for users | The tests |
| Copies of examples in the README | GitHub and PyPI can't include files | A test |
| `docs/study.json` | It holds measurements of one day, which nobody can make again later | Nothing. The page has its date |
| `CHANGELOG.md` | It is the only place that keeps the entries after a release | `just release` writes it |

If such a file is never worth reading in a pull request, mark it as `linguist-generated` in `.gitattributes`, and GitHub collapses it.
