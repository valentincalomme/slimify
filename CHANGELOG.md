# Changelog

What changed in each release, for people who use slimify. The changes for the next release are in [changes](https://github.com/valentincalomme/slimify/tree/main/changes).

<!-- towncrier release notes start -->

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
