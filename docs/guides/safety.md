# How it stays safe

A smaller wheel is only worth it if it does the same. This is what slimify does to make sure.

## For each module

- Code is never regenerated. Slimify cuts the comments and docstrings out, and leaves every other character where it is.
- The syntax tree of the result has to be the same as before, on the same lines. After changing docstrings, everything but the docstrings has to be the same.
- If a module can't be parsed or fails this check, it stays as it was, and the report says so.

## For the wheel

- `RECORD`, the list of files and hashes in a wheel, is updated to match.
- Metadata, licences in the metadata, headers, scripts and type stubs are left alone.
- Order, timestamps and permissions stay the same, so the same input gives the same wheel. Another version of Python can compress a little differently, which changes the bytes of the wheel but not the files in it.
- The new wheel appears in one step. If something goes wrong, the original is still there.

## In the tests of slimify

- Every kind of comment and docstring has its own test, with the code before and after.
- The standard library of Python is slimmed, and has to stay the same program.
- An example wheel is slimmed with six combinations of settings and installed with pip. Its commands, tracebacks and tests have to give the same result.
- The test suites of click, more-itertools and tabulate run against their slimmed wheels, and each test has to give the same result as with the original.
- Slimify slims itself. The slimmed copy has to pass the same tests, and has to turn the original wheel of slimify into the very same slimmed wheel.

## What it can't know

- Whether other packages use your tests. Use `--keep` if they do.
- Which modules compiled code imports, and names that are put together while running.
- Which code reads docstrings. NumPy changes its own docstrings when it is imported, so `import numpy.ma` stops working without them. Compare wheels with [`slimify verify`](verify.md) after changing docstrings, or let [`slimify diagnose`](diagnose.md) find the ones that are needed.
- Whether a module is valid for another Python version than the one that slimify runs on. Newer syntax can't be parsed by an older Python, so such modules are left alone. Use the newest Python that you support.
