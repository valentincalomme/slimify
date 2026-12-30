# Changelog

What changed in each release, for people who use slimify. The changes for the next release are in [changes](https://github.com/valentincalomme/slimify/tree/main/changes).

<!-- towncrier release notes start -->

## 0.1.0rc2 (2026-12-30)

### Added

- Add `slimify config`, which shows every setting that slimify uses and where it comes from, without passwords. ([#59](https://github.com/valentincalomme/slimify/pull/59))
- Add `overrides` to the settings file, which give some files their own `comments` and `docstrings` settings, for example to keep the comments in one module. ([#50](https://github.com/valentincalomme/slimify/pull/50))
- Add `# slimify: keep-comments` and `# slimify: keep-docstrings`, which keep all comments or docstrings of a file, and let comments for slimify follow another comment. ([#50](https://github.com/valentincalomme/slimify/pull/50))
- Add `index-url`, which looks up packages in a private index. A password for it can come from the settings of pip or from `SLIMIFY_INDEX_URL`. ([#47](https://github.com/valentincalomme/slimify/pull/47))
- Add `--forbid-comments` to `slimify check`, which fails when a wheel still holds comments of these kinds, and lists them. ([#43](https://github.com/valentincalomme/slimify/pull/43))
- Add the promise that slimming is deterministic and idempotent: the same wheel and settings give the same files on every system, and slimming a wheel again changes nothing. ([#60](https://github.com/valentincalomme/slimify/pull/60))
- Add `--verbose` and the variable `SLIMIFY_VERBOSE`, which print a log of what slimify does. It hides passwords in web addresses. ([#49](https://github.com/valentincalomme/slimify/pull/49))
- Add the savings of each removed file to `slimify slim --json`. ([#64](https://github.com/valentincalomme/slimify/pull/64))

### Changed

- Show the size of the wheel in the badge too, next to the percentage saved. ([#53](https://github.com/valentincalomme/slimify/pull/53))

### Fixed

- Fix the exit code after a bug in slimify itself. It is now 2, because 1 means that a wheel fails a check. ([#49](https://github.com/valentincalomme/slimify/pull/49))
- Fix errors from pip and build tools, which were printed on one line with `\n` in it. ([#49](https://github.com/valentincalomme/slimify/pull/49))


## 0.1.0rc1 (2026-12-30)

### Added

- Add the files of more build backends, such as `Cargo.toml`, `hatch_build.py`, `poetry.lock` and `uv.lock`, to those that slimify removes. ([#32](https://github.com/valentincalomme/slimify/pull/32))

### Fixed

- Fix the error for damaged wheels, and for wheels with a file called `.` or `x.data`. Some of them ended in a traceback. ([#11](https://github.com/valentincalomme/slimify/pull/11))
- Fix warnings from Python about escapes such as `\d` in the docstrings of a wheel. They were not about your own code. ([#11](https://github.com/valentincalomme/slimify/pull/11))


## 0.1.0rc0 (2026-12-29)

### Added

- Add `slimify inspect`, which shows what a wheel is made of, lists its unnecessary files and estimates how much smaller it would be without them. ([#1](https://github.com/valentincalomme/slimify/pull/1))
- Add `slimify check`, which fails when a wheel holds unnecessary files or is too large. ([#2](https://github.com/valentincalomme/slimify/pull/2))
- Add `slimify inspect --package`, which looks inside any package from the index. ([#2](https://github.com/valentincalomme/slimify/pull/2))
- Add `max-total-size` for `slimify check`, a limit for a wheel with its dependencies. `include-dependencies` and `exclude-dependencies` choose which ones count. ([#2](https://github.com/valentincalomme/slimify/pull/2))
- Add `slimify badge`, which makes a badge with the percentage saved. ([#2](https://github.com/valentincalomme/slimify/pull/2))
- Add settings from `slimify.toml`, `.slimify.toml`, `pyproject.toml` and environment variables. ([#2](https://github.com/valentincalomme/slimify/pull/2))
- Add `slimify slim`, which writes a smaller wheel. It removes unnecessary files, and on request comments (`--comments`) and parts of docstrings (`--docstrings`). `--dry-run` shows what would change. ([#2](https://github.com/valentincalomme/slimify/pull/2))
- Add a GitHub Action, and a hook for prek and pre-commit, that fail when a wheel is too large. ([#2](https://github.com/valentincalomme/slimify/pull/2))
- Add `slimify verify`, which imports every module of two wheels and reports differences. ([#2](https://github.com/valentincalomme/slimify/pull/2))
- Add support for Python 3.11, 3.14 and 3.15. ([#2](https://github.com/valentincalomme/slimify/pull/2))
- Add `slimify inspect --dependencies`, which shows the size with everything that gets installed, and what each dependency brings in. ([#2](https://github.com/valentincalomme/slimify/pull/2))
- Add `slimify diagnose`, which finds the docstrings and files that a package breaks without, and shows what needs them. ([#2](https://github.com/valentincalomme/slimify/pull/2))
