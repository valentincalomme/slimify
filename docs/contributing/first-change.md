# Make your first change

This page takes you through one small change, from an empty directory to a pull request. The example teaches slimify that `.envrc` is unnecessary, a file with settings for [direnv](https://direnv.net). It is left out on purpose, so that everyone can practise with it. Follow the first six steps with it, and then do the same for a change of your own.

## 1. Set up

Fork the repository on GitHub and clone your fork. Then install the tools. The easiest way is with [mise](https://mise.jdx.dev/getting-started.html):

```bash
mise trust
mise install
mise exec -- just install
```

You can also open the project in a devcontainer, or install the tools yourself. [Set up the project](setup.md) explains all three.

Run the fast tests once, so that you know that everything works before you change it:

```bash
just coverage
```

## 2. Find the place

[How slimify is built](architecture.md) says what each module does. This change is about which files are unnecessary, so it belongs in `src/slimify/_rules.py`. There, `LEFTOVER_FILES` lists the names of files that developers leave behind.

## 3. Write a test that fails

`tests/test_inspection.py` has a list of paths, each with the category that slimify should give it. Add a line:

```python
("demo/.envrc", Category.LEFTOVERS),
```

Run the tests with a word from their name:

```bash
just test -k unnecessary_files
```

One test fails. That is good, because now you know that it tests something.

## 4. Make it pass

Add `".envrc"` to `LEFTOVER_FILES`, and run the same command again.

For a new rule, also ask what could go wrong. Could a package need a file with this name while it runs? Slimify already keeps a leftover when the code has its name in a string. If that isn't enough, add the path to the test for files that are left alone.

## 5. Tell the users

- If people will notice the change, describe it for the changelog. A `feat` or `fix` always needs this. Use the number of your pull request, or leave it out if you don't have one yet:

    ```bash
    just change added
    ```

    Replace the text in the file that this makes with one line, such as "Add `.envrc` to the files that are removed as leftovers."

- If a page of the documentation is no longer complete, change it too. `docs/guides/slimming.md` has a table with examples of each category. It doesn't list every file, so this change can do without.

## 6. Check everything

```bash
just fix
just check
```

The first formats the code. The second runs the linters, the type checker and all tests, and takes a few minutes because some tests install real packages.

## 7. Open a pull request

This step is for a change of your own.

Commit with a message in the [format of the project](pull-requests.md#the-format-of-commits-and-titles), such as `feat: remove files of direnv`. A git hook tells you if something is wrong with it. Push your branch, and open a pull request with the same kind of title.

In the description, say why the change is needed and how you tested it. CI then runs the tests on Linux with every supported version of Python, and on macOS and Windows with the oldest and newest.
