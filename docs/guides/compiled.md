# Tidy compiled code

Compiled code takes most of the space in many wheels, and some of it is of no use to your users. `slimify inspect` shows two things that a different build can leave out: symbols for debuggers, and second copies of a file.

```console
--8<-- "tests/usage/compiled.console"
```

They show up when they take at least 1% of the wheel, or with `--all`. `slimify slim` leaves them in, because [removing them later can break a library](#why-slimify-doesnt-remove-them).

For now, slimify finds symbols only in wheels for Linux. It finds copies in every wheel.

## Leave out symbols

A compiler can add two things that a program doesn't need to run:

- **Debug information** links each instruction to a line of the source. It is often larger than the code itself. Compilers add it with the option `-g`, which Python itself may pass on to the build of your package.
- **The symbol table** has the names of all functions, also those that nothing outside the file can use. Profilers and crash reports show these names.

This is what they took in some wheels for Python 3.13 on Linux, in December 2026:

| Wheel | Symbols | Share of the download |
| --- | ---: | ---: |
| uvloop 0.24.0 | 3.7 MB | 82% |
| PyYAML 6.0.5 | 0.6 MB | 76% |
| aiohttp 3.14.5 | 1.3 MB | 70% |
| h5py 3.16.0 | 1.2 MB | 22% |
| pillow 13.0.0 | 1.1 MB | 15% |
| pyarrow 27.0.0 | 7.4 MB | 12% |

Leave them in if you want useful crash reports from your users, or if they profile your code. Otherwise, choose the way that fits your build:

=== "C, C++ or Cython"

    Tell the linker to leave them out, with an environment variable for the build:

    ```bash
    LDFLAGS="-Wl,--strip-all" uv build --wheel
    ```

    This works with setuptools and meson-python on Linux. scikit-build-core already does it for release builds.

=== "cibuildwheel"

    Let auditwheel do it, which also covers the libraries that it adds:

    ```toml title="pyproject.toml"
    [tool.cibuildwheel.linux]
    repair-wheel-command = "auditwheel repair --strip -w {dest_dir} {wheel}"
    ```

=== "Rust, with maturin"

    ```toml title="pyproject.toml"
    [tool.maturin]
    strip = true
    ```

Then build again, and compare the two with `slimify inspect`. Run your tests against the new wheel too.

## Keep one of each file

A wheel can't hold links. If a build makes `libwords.so` as a link to `libwords.so.2`, both end up in the wheel as a full copy. pyarrow 27.0.0 has three copies of some libraries, which take 2% of the wheel.

At runtime, a library is opened by the name that others were linked with. This shows that name:

```bash
readelf -d greetings/fast.so | grep NEEDED
```

Keep the file with that name, and leave the others out of the build. Be careful with a library that other packages link to, because they may need the name without a version.

Copies of other files count too, such as an image that is in two directories. Python modules, type stubs, metadata and unnecessary files don't.

## Why slimify doesn't remove them

The `strip` program can remove symbols from a finished wheel, but the result depends on which one you have. We tried two on 25 packages:

- After `strip` from GNU binutils 2.42, every compiled file still loaded. For nine of the packages we also ran a part of their tests, with the same results as before.
- After `llvm-strip` 18, h5py, psycopg-binary and scipy no longer worked. The error was `ELF load command address/offset not page-aligned`.

The likely cause is auditwheel, which changes the layout of a library when it adds others to the wheel. auditwheel itself strips first and makes its changes after that, to avoid broken files. So do it in the build, where your tests see the result.
