---
render_macros: true
---

# See what a wheel is made of

`slimify inspect` shows what takes the space in a wheel, and which files it could do without. The wheel is not changed.

=== "Recording"

    {{ recording("inspect", "A terminal, where slimify inspect lists what the wheel is made of with a bar for each part, and the tests that it could do without") }}

=== "Text"

    ```console
    --8<-- "tests/usage/inspect.console"
    ```

Add `--build` instead of a wheel to build the project in the current directory and look at the result.

## How to read it

- Sizes and shares are of the download, so after compression. They add up to the size of the wheel.
- Code, comments and docstrings are parts of the same modules. Slimify measures how much smaller each module gets without its comments, and then without its docstrings.
- "Compiled code" is files such as `.so` and `.pyd`, "Type stubs" is `.pyi` files, and "Other files" is everything else that is installed, such as data.
- "Symbols for debuggers" and "Copies of a file" are a part of the sizes above them. They only show up when they take at least 1% of the wheel, or with `--all`. [Tidy compiled code](compiled.md) explains what you can do about them.
- "It could be smaller if it were only for" shows what you would save with [a wheel for each version or system](concise.md#publish-a-wheel-for-each-version-or-system). It only shows up for at least 1% of the wheel, or with `--all`.
- "Metadata" is what installers need, and the end of the zip file.
- In a terminal, each part also has a bar, which compares it with the largest part. Yellow bars are unnecessary files.
- "Unnecessary" marks files that `slimify slim` removes. [Slim a wheel](slimming.md#unnecessary-files) explains how it finds them.

Comments and docstrings count in full here, licences included. What `slimify slim` can save is a little less, because it keeps some of them.

### On slimify itself

{{ run_on_itself("slimify inspect dist/*.whl") }}

## Count the dependencies too

A small wheel can still mean a large download, because of the packages that it needs. Add `--dependencies` to see them:

=== "Recording"

    {{ recording("dependencies", "A terminal, where slimify inspect --dependencies lists what each dependency of a wheel adds to the download") }}

=== "Text"

    ```console
    --8<-- "tests/usage/dependencies.console"
    ```

- "Brings in" is the size of a dependency together with everything that it needs.
- "Saves if dropped" leaves out what is needed for another reason too. Here, dropping `dates` saves nothing, because `payments` and `reports` need it as well.
- Sizes are of the download, for the newest versions that fit together.

Dependencies differ between systems and versions of Python. Slimify counts them for the ones that it runs on, so run it in each environment that you care about, for example in CI. Add `--extras NAMES` to count the dependencies of extras.

This needs pip or uv, which looks up the packages in the index that it is set up for, or in [a private index](private-index.md) that you choose. Nothing is installed. A dependency that has no wheel is an error, since building one would run its code.

### Why is a dependency so large?

`--package` downloads a package and shows what it is made of. Give a name, or also a version, as in `rich==15.0.0` or `"rich<15"`:

```console
--8<-- "tests/usage/package.console"
```

These are common reasons, measured on 29 December 2026 for Python 3.13 on Linux:

| Package | Size | What takes most of it |
| --- | ---: | --- |
| pyarrow 27.0.0 | 62.7 MB | 96% compiled code, with support for several cloud services |
| botocore 1.45.9 | 17.7 MB | 97% data: descriptions of every AWS service |
| numpy 2.6.0 | 16.4 MB | 79% compiled code, almost half of the wheel is one library for linear algebra |
| pandas 3.1.2 | 12.0 MB | 52% compiled code, and 28% tests |
| babel 2.19.0 | 11.0 MB | 98% data: languages and countries |
| matplotlib 3.11.2 | 9.9 MB | 49% data, such as fonts |
| pygments 2.21.1 | 1.3 MB | 83% code: hundreds of programming languages |

Often most of it is there for everyone, while each user needs a small part. In your own package, you can [make such parts optional](extras.md).

### Is it worth it?

Small numbers are not everything: writing the code of a dependency yourself means that you maintain it. Look first at a large dependency that you use for something small, and at whether it can be an extra.

## For other tools

`--json` prints the full report, with sizes in bytes and the installed size of each part. [The reference](../reference/commands.md#what-json-prints) says what all the fields mean. `--markdown` prints tables for a pull request or the summary of a CI run:

```console
--8<-- "tests/usage/markdown.console"
```
