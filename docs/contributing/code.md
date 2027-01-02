# How it changes code

`slim_source` in `_source` gets the source of one module, and returns it without the comments, docstrings and code that have to go.

## Cut, never rewrite

Python can turn a syntax tree back into code with `ast.unparse`. Slimify doesn't do that, because it would change every line. It only uses the tree to find out where something is, and cuts those characters from the original text:

```python
--8<-- "tests/usage/test_internals.py:source"
```

Lines that become empty stay. Tracebacks from users then show the same line numbers as the repository. Empty lines cost almost nothing after compression.

## The steps

1. **Parse.** If this Python can't parse the module, it stays as it is.
2. **Find comments** with `tokenize`. Unlike a search for `#`, this can't mistake a part of a string for a comment.
3. **Look for comments for slimify**, such as `# slimify: keep`. They [protect a line or the whole file](../guides/slimming.md#protect-code), and stay themselves. Otherwise a second run would remove more than the first.
4. **Remove code** with `_code`, if the settings ask for it. This comes first, because it can take comments along, and the only use of a docstring.
5. **Remove comments** of the chosen kinds, with `_comments`. Licence notices, the `#!` line and the encoding stay. `slimify check` asks the same function, so it never refuses a comment that slimming can't remove.
6. **Choose docstrings.** Each one gets a set of scopes, such as `methods`, `private` and `private-methods`. The settings say what has to go for each scope.
7. **Edit docstrings**, starting with the last one, so that the positions of the others stay right.
8. **Compare.** The result has to be the same program.
9. **Remove spaces and lines** with `_layout`, and compare again. This comes last, because it can move lines.

Type stubs only go through the steps for comments.

## The comparison

`is_same_program` is what makes the rest safe. It parses the source before and after, and compares the two trees with `is_same_tree`:

- If only comments were removed, everything has to be the same, with the position of every piece of code.
- If docstrings changed, those are left out of both trees. What remains has to be the same, with every statement on the same line. The result also has to compile.

`_code` changes the program on purpose. It makes each change twice, in the text and in the tree. Then it parses the new text, which has to give the tree that it made, with every statement on the same line. After `_layout`, the tree has to be the same as before, and without `lines` the line numbers too.

If there is a difference, `slim_source` raises `CannotSlimError`, and the module stays as it was. So a mistake in one of the other steps costs some savings, but it can't break a package. Never go around this check for a new feature. If the feature changes the tree on purpose, make the comparison more precise instead.

## Details about docstrings

- **A body can't be empty.** If the docstring is all there is in a function or class, `pass` takes its place.
- **A second string would become the docstring.** `pass` prevents that too.
- **Commands keep theirs.** Click and Typer show the docstring of functions with a `command`, `group` or `callback` decorator.
- **A module that uses its own `__doc__` keeps it**, because it often is the description of a command.

`_trim` removes parts of a docstring. It trims the text as it is written in the file, and also the string that this text stands for. The results have to match, so escapes such as `\n` can't lead to a wrong cut. The first line always stays.

## Details about code

- **`_target` says where a wheel can be installed**, from its name and `Requires-Python`. A condition only counts if it is the same everywhere there. Upper limits in `Requires-Python` don't count, because uv ignores them.
- **`choose_kinds` adds what is automatic.** `WheelContents` does this once, for the general setting and for each override, so everything after that only sees the kinds to remove. Only the name of a wheel counts for it, not `Requires-Python`.
- **`else` becomes `if 1`** when the branch above it goes. Moving the code to the left would change lines that nobody asked to change, and the strings in them.
- **Dead code can still matter.** A `yield` that never runs makes a function a generator, and `global` changes what a name means. Such a branch stays.
- **Files follow the code.** If only code that goes refers to a file, that file is unnecessary too. Otherwise a second run would remove more.

## If you add something to remove

- Slimming the result again has to change nothing. Removing one thing can bring another to light, such as a comment that matches a pattern once the `# noqa` behind it is gone. `tests/test_repeatable.py` looks for such cases, so add what you remove to the code that it makes up.
- Think about who would miss it, and choose a name for the setting that says what goes.
- It can't be on by default, unless nobody can use what goes. See [Design decisions](decisions.md#only-what-nobody-can-use-goes-by-default).
- Add a test with code before and after to a file in `tests/source`, and an example for the page [Slim a wheel](../guides/slimming.md). A test fails if that example is missing.
- Run `just explore`, which tries thousands of made-up programs.
