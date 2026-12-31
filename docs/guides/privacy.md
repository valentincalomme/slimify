---
render_macros: true
---

# Keep internal notes private

A wheel shares more than your program. Anyone who can download it can open it, because a wheel is a zip file. If you develop in private and publish on PyPI, or send a wheel to customers, outsiders can read everything in it.

Slimify removes much of what you wrote only for each other. It doesn't hide your code, so read [what stays](#what-stays) too.

## What a wheel can give away

- **Tests** can point at bugs that are still open. This one tells every reader what to try:

    ```python
    --8<-- "tests/usage/privacy/shipped_test.txt"
    ```

- **TODOs and other comments** can name customers, people, plans and weak spots.

- **Docstrings of private code** are often written for colleagues.

- **Leftovers**, such as a `.env` file or the settings of your tools, can hold passwords or the names of internal systems.

## What to remove

Tests and the leftovers that slimify knows go by default. Comments and docstrings only go if you ask:

```toml title="pyproject.toml"
--8<-- "tests/usage/privacy/pyproject.toml"
```

Take `all` comments here, not only `todos`. A remark about a customer doesn't have to start with `TODO`.

=== "Before"

    ```python
    --8<-- "tests/usage/privacy/before.txt"
    ```

=== "After"

    ```python
    --8<-- "tests/usage/privacy/after.txt"
    ```

The notes are gone, but the problem isn't. Someone who reads `is_signed_in` closely can still see that it never looks at the password. Slimify takes away the signpost, so fix the bug as well.

For files that slimify doesn't know, use [`remove`](slimming.md#choose-files-yourself).

## What stays

| What | What you can do |
| --- | --- |
| The code, with its names, texts and error messages | Expect that people read it |
| Public docstrings | Write them for users, or remove them with `docstrings = ["all"]`. [A few always stay](slimming.md#what-always-stays) |
| Comments that belong to a licence or copyright notice, except TODOs and those for tools. At the top of a file, these are all comments up to the first line of code | Put other comments below the first line of code |
| Docstrings in type stubs, and comments for type checkers there, such as `# type: ignore` | Keep notes out of them |
| Comments in scripts, and in files that aren't Python, such as JavaScript or SQL | Clean them up before you build. `slimify check` can't find them |
| Modules that slimify can't read. The report lists them | Run slimify with the newest Python that you support |
| What you protect with `keep` or [a comment for slimify](slimming.md#protect-code) | Check that it holds no notes |
| Tests that the rest of the package imports | Move what is needed out of the tests |
| The metadata, with your README and often a name and email address | Check the `[project]` table |

## Let slimify guard it

It is easy to forget a setting, and then the notes are published. `--forbid-comments` makes `slimify check` fail when a wheel still holds comments. Here someone forgot to ask for their removal:

```console
--8<-- "tests/usage/forbid_comments.console"
```

Slimify's own wheel holds comments too. Its repository is public, so that is fine here:

{{ run_on_itself("slimify check dist/*.whl --forbid-comments all") }}

It takes the same kinds as [`--comments`](slimming.md#comments), so `todos` only refuses those. A wheel that was slimmed with some kinds passes the check with the same kinds. So licence notices are fine, but a TODO in one is not.

What you chose to keep, with `keep` or a comment for slimify, doesn't count. To allow comments in some modules, give those [settings of their own](slimming.md#settings-for-some-files). A module or type stub that slimify can't read makes the check fail too, because it may hold anything.

Run this on the small wheel, just before you upload it. In a file or the environment, the setting is called [`forbid-comments`](../reference/configuration.md#all-settings). Then it also counts for the [hook](limits.md#before-you-push), which needs `args: [--slim]` to look at the wheel after slimming. Otherwise it refuses every comment in your code.

## The other ways out

Slimify only changes the wheel that you give it. The same notes can leave in other ways:

- **The source distribution (sdist).** `uv build` and `python -m build` make one too, with all comments and often the tests. If you upload it, a clean wheel doesn't help.
- **Earlier releases.** They stay as they were. [Yanking](https://docs.pypi.org/project-management/yanking) a release on PyPI doesn't remove it. Deleting does, but not from the computers and mirrors that already have a copy.
- **A public repository.** If your code is there, so are the comments and their history.

To publish only wheels, build only wheels:

```bash
uv build --wheel --out-dir built
slimify slim built/*.whl -o dist
```

Then upload what is in `dist`. This has a price: people can only install your package where one of your wheels fits, and some Linux distributions want the source. A wheel that ends in `py3-none-any.whl` fits every system.

!!! warning "If a password or key was published"

    Replace it right away. Removing it from the next wheel doesn't make it secret again.

## Look before you upload

`slimify check` doesn't look at docstrings, texts in the code or other kinds of files. So unpack the small wheel now and then, and search it for words that shouldn't be there:

```bash
python -m zipfile -e dist/greetings-1.0-py3-none-any.whl unpacked
grep -rniE "todo|fixme|hack|acme" unpacked
```

Add the names of your customers, projects and internal systems. No output means that none of these words were found, not that nothing private is left.

### Search for passwords and keys

A tool that looks for secrets in your repository can miss one that ends up in the wheel. It doesn't see files that git ignores, but [some build backends](backends.md#what-ends-up-in-the-wheel) put those in the wheel. Slimify removes the few that it knows by name, such as `.env`, and doesn't look for secrets itself.

So let such a tool search the unpacked wheel too. With [Gitleaks](https://github.com/gitleaks/gitleaks), for example:

```bash
gitleaks dir unpacked
```

Don't point it at `dist` instead. Gitleaks 8.30 doesn't open files that end in `.whl`, and then says "no leaks found". If you publish the source distribution as well, unpack and search that too.
