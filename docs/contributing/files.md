# How it finds unnecessary files

This is the core of slimify, and the part where a mistake hurts most. It works in two steps. The first is quick and suspicious: which files have a name that looks unnecessary? The second is careful: which of those does the package use after all?

## Step 1: look at the path

`categorize` in `_rules` gets a path and the names of the other files, but not what is in them, and returns a category or `None`:

```python
--8<-- "tests/usage/test_internals.py:rules"
```

The path is where the file is once installed, so a wheel with a `.data/purelib` directory gets the same answers.

Some things are left out of the rules on purpose:

- **Headers and `.pxd` files.** Other packages compile against them. The same is true for everything in an `include` directory.
- **A `.pyc` file without a `.py` file.** It is the only copy of that module.
- **Skills for coding agents.** Whatever is next to a `SKILL.md` belongs to it, so `find_skill` looks for that file, and only the directories in front of the skill count.
- **A file such as `test_data.py`.** Its name says little, so slimify only flags such a file when it defines tests.

## Step 2: follow the imports

Rules for names alone go wrong with real packages. `django.test` is part of Django's public API, and `boto3/examples` holds text that boto3 reads. So `WheelContents.find_in_use` looks at what the code does:

1. Start with every module that is not a candidate, and with the modules behind the commands and plugins in `entry_points.txt`.
2. Read what each of them mentions, and go to the modules that it imports.
3. If that leads to a candidate, the package needs it, and what the candidate mentions counts too.
4. When there are no more imports to follow, look at the candidates that are left. If one of them may be opened as a file, go on from there.
5. Stop when nothing new turns up.

`find_references` tells what a module mentions. It also looks at strings, because modules can be imported by name and files are opened by name:

```python
--8<-- "tests/usage/test_internals.py:references"
```

## When a name in a string is enough

| Category | Kept without an import when |
| --- | --- |
| Tests | They are data next to a test package that is in use |
| Documentation and examples | A part of their path is in a string, or they are in a package that is in use |
| Sources and leftovers | Their file name is in a string |
| Sources | Another source file of the same package is in use, as in Cython, which compiles them for its users |
| Bytecode, and files that the user chose | Never |

Docstrings don't count as strings here, because they are for people. If they did, a file could become unnecessary once the docstring that names it is gone, and slimming twice would remove more than slimming once.

The word "test" in a string does not save the tests, because many programs use it for something else. A full name such as `"greetings.tests.run"` does count, as an import.

## What the user says wins

`keep` wins over `remove`, and both win over the rules. Files that match `keep` are never candidates. Files that match `remove` go even if the package uses them.

## How much a file saves

Files in a zip are compressed one by one. So `entry_size` can tell what each of them takes: its compressed data, and two headers with its name. `slim` usually saves a little more than that. The list of files gets shorter, and slimify may compress what stays a little better.

## If you add a rule

- Try it on wheels of well-known packages with `slimify inspect --package NAME`, and look at what is newly flagged.
- Look for a package that needs such a file. If there is one, a rule for the path isn't enough.
- Add a path that has to be flagged and one that has to stay to `tests/test_inspection.py`.
