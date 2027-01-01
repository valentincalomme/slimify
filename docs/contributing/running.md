# How it runs and measures packages

Most of slimify only reads. This page is about the parts that start other programs: Python for `verify` and `diagnose`, and pip for the dependencies.

## Compare two wheels

`verify_wheel` unpacks both wheels, each into a temporary directory. It then imports every module that both have, in a new Python process, with that directory first in `PYTHONPATH`. It compares two things for each module: whether the import works, and which names the module has afterwards.

A module can end the whole process, for example with `os._exit` or a crash in compiled code. So the process writes a line to a log before and after each import. If a line is missing at the end, slimify knows which module did it, and starts a new process for the ones that are left.

Modules that can't be imported from the first wheel either don't count. Often they need something that isn't installed.

`slimify slim --verify` installs what is needed first. pip says what that is, and installs it in a temporary directory with `--target`, which comes after the unpacked wheel in `PYTHONPATH`. The package itself is left out. Otherwise Python could find a file there that is missing in the smaller wheel. The comparison uses a smaller copy that is thrown away. What gets written is made again, and it is the same because [slimming always gives the same result](../guides/safety.md#the-same-result-every-time).

With a command, `verify_wheel` also runs that with both wheels. Before it trusts the answer, it checks the command itself. The command has to succeed with the original wheel, and fail when every module is emptied. Otherwise it tests the source directory instead of the wheel, and the answer would mean nothing. `diagnose_wheel` does the same check, with the same function.

## Find what is needed

`diagnose_wheel` removes everything that the settings ask for. If the package still works, it is done. If not, something has to stay, and trying all docstrings one by one would take far too long.

So it searches by halves. It lists everything that can go, and looks for the shortest start of that list that breaks the package. The last item of that start is needed. It puts this item back, and searches again until nothing breaks.

With 1,634 docstrings, as in NumPy, one search takes about 11 tries instead of 1,634. This is why the command that you pass runs many times.

An item is a file, the comments of a module, or one docstring. `slim_wheel` also accepts a list of what has to stay, so that `diagnose` can write the final wheel with it:

```python
--8<-- "tests/usage/test_internals.py:needed"
```

It can keep slightly too much when things that are needed depend on each other. What it leaves out is always tested together, so the result works.

## Measure dependencies

`measure_dependencies` asks pip what it would install in an empty environment, with `pip install --dry-run --report`. This has a few advantages over working it out ourselves:

- pip knows the rules for versions, extras and systems.
- It uses the index that the user has set up, also a private one, and finds the password for it.
- Nothing is installed, and `--only-binary=:all:` makes sure that no package is built. Building would run its code.

The answer lists what gets installed, but not how large it is. Slimify asks the index for the size of each file with a `HEAD` request, which downloads nothing.

A private index often refuses that request, because it has no password. pip removes the password from its report, and it can come from places that only pip knows, such as a keyring. So slimify lets `pip download` fetch the files that it has no size for, and measures those. `index-url` goes to pip in an environment variable, because everyone on a computer can see the arguments of a program.

`slimify history` is the exception that asks the index itself. [Design decisions](decisions.md#ask-the-index-about-earlier-releases) has the reason.

The rest is a graph, with a package and one of its extras in each node. "Brings in" is everything that can be reached from a dependency. "Saves if dropped" is what can't be reached any more without it.

pip answers for the Python and system that it runs on. That is why slimify can't count for another system, and why the documentation tells users to run it in each environment that they care about.
