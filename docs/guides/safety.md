# How it stays safe

A smaller wheel is only worth it if it does the same. This is what slimify does to make sure.

## For each module

- Code is never regenerated. Slimify cuts out what you chose, and leaves every other character where it is.
- The syntax tree of the result has to be the same as before, on the same lines. After changing docstrings, everything but the docstrings has to be the same.
- With [`code`](slimming.md#parts-of-the-code), the program changes on purpose. Slimify then works out which syntax tree to expect, and the result has to match that one.
- If a module can't be parsed or fails this check, it stays as it was, and the report says so.

## For the wheel

- `RECORD`, the list of files and hashes in a wheel, is updated to match.
- Metadata, licences in the metadata, headers and scripts are left alone. From type stubs, only comments can go.
- Order, timestamps and permissions stay the same.
- The new wheel appears in one step. If something goes wrong, the original is still there.

## The same result every time

Slimming is deterministic and idempotent. You can rely on this:

- **The same files everywhere.** The same wheel, settings and version of slimify give a wheel with the same files in it, on every system.
- **The same bytes on the same system.** The new wheel is then the same to the byte, so its hash is too.
- **Once is enough.** Slimming a slimmed wheel with the same settings gives back the very same wheel.

The bytes can differ between systems, because Python doesn't compress the same way everywhere. Python on Windows uses another library for it since version 3.14, for example. So compare the files in two wheels if they were slimmed on different systems, not their hashes.

There is one exception to the first rule. A module with syntax that is too new for the Python that runs slimify is left alone, and a newer Python can slim it. The report lists such modules.

Whether something is removed never depends on how well it compresses. If another program compressed the original very well, the new wheel can therefore be a little larger. The report says so if that happens.

## In the tests of slimify

- Every kind of comment and docstring has its own test, with the code before and after.
- The standard library of Python is slimmed, and has to stay the same program.
- Made-up modules and wheels, the standard library, and wheels of click, more-itertools and tabulate are slimmed twice. The second time may not change anything.
- An example wheel is slimmed with six combinations of settings and installed with pip. Its commands, tracebacks and tests have to give the same result.
- The test suites of click, more-itertools and tabulate run against their slimmed wheels, and each test has to give the same result as with the original.
- Slimify slims itself. The slimmed copy has to pass the same tests, and has to turn the original wheel of slimify into the very same slimmed wheel.

## What it can't know

- Whether other packages use your tests. Use `--keep` if they do.
- Which modules compiled code imports, and names that are put together while running.
- Which code reads docstrings. NumPy changes its own docstrings when it is imported, so `import numpy.ma` stops working without them. Compare wheels with [`slimify verify`](verify.md) after changing docstrings, or let [`slimify diagnose`](diagnose.md) find the ones that are needed.
- Whether a module is valid for another Python version than the one that slimify runs on. Newer syntax can't be parsed by an older Python, so such modules are left alone. Use the newest Python that you support.
