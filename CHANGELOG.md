# Changelog

What changed in each release, for people who use slimify. The changes for the next release are in [changes](https://github.com/valentincalomme/slimify/tree/main/changes).

<!-- towncrier release notes start -->

## 0.3.0 (2027-01-02)

### Added

- Add a hint to `slimify inspect` about how much smaller a `py3-none-any` wheel could be if it were only for one version of Python or one system. ([#131](https://github.com/valentincalomme/slimify/pull/131))

### Changed

- Remove code for other versions of Python or systems by default if the name of a wheel says where it runs, such as `cp313-cp313-win_amd64`. Use `--code none` to keep it. ([#131](https://github.com/valentincalomme/slimify/pull/131))


## 0.3.0rc0 (2027-01-01)

### Added

- Add `slimify history`, which shows how large every release of a package is, as published and slimmed, and draws a chart of it. ([#119](https://github.com/valentincalomme/slimify/pull/119))
- Add the input `slimify-command` to the GitHub Action, which runs the version of slimify in your lock file, such as `uv run slimify`. ([#121](https://github.com/valentincalomme/slimify/pull/121))
- Add `slimify skill --check`, which fails when the instructions for coding agents in your project are missing or come from another version of slimify. ([#125](https://github.com/valentincalomme/slimify/pull/125))


## 0.2.0 (2026-12-31)

### Added

- Add `slimify skill`, which writes instructions for coding agents to your project. `slimify --help` also says where they are in the package. ([#117](https://github.com/valentincalomme/slimify/pull/117))

### Fixed

- Fix patterns such as `dist/*.whl` for `slimify verify` and `slimify badge` on Windows. ([#117](https://github.com/valentincalomme/slimify/pull/117))
- Fix the removal of examples and other files from skills for coding agents that a package ships. ([#117](https://github.com/valentincalomme/slimify/pull/117))


## 0.1.1 (2026-12-31)

The first final version. This part has what is new since 0.1.0rc3. The parts about the trial versions in the [changelog](https://github.com/valentincalomme/slimify/blob/main/CHANGELOG.md) describe the rest of what slimify can do. There is no 0.1.0, because PyPI doesn't accept that number for slimify any more.

### Added

- Add `.config/slimify.toml` and other places of mise to where slimify looks for settings, and the input `config` to the GitHub Action for a file elsewhere. As in mise, `.slimify.toml` now wins over `slimify.toml`. ([#112](https://github.com/valentincalomme/slimify/pull/112))
- Add `slimify check --slim`, which checks a wheel as it will be after slimming. The hook takes it with `args: [--slim]`. ([#112](https://github.com/valentincalomme/slimify/pull/112))
- Add `slimify slim --summary FILE`, which adds a table with the old and new sizes to a file. The GitHub Action shows it in the summary of the run. ([#112](https://github.com/valentincalomme/slimify/pull/112))

### Changed

- Show in `slimify config` which values each setting replaces, and warn about settings files that are ignored because another one comes first. ([#112](https://github.com/valentincalomme/slimify/pull/112))
- List the unnecessary files in `slimify check`, and show every setting in the log of the GitHub Action. ([#112](https://github.com/valentincalomme/slimify/pull/112))


## 0.1.0rc3 (2026-12-31)

### Added

- Add `slimify compare`, which shows what made a wheel larger or smaller than an older one, such as the latest release on PyPI. ([#97](https://github.com/valentincalomme/slimify/pull/97))
- Add the setting `code`, which removes asserts, debug logs, type hints, spaces, empty lines, or code for versions and systems that the wheel is not for. ([#93](https://github.com/valentincalomme/slimify/pull/93))
- Add a build hook for Hatch, which slims every wheel while it is built. It uses the same settings as `slimify slim`. ([#98](https://github.com/valentincalomme/slimify/pull/98))
- Add `slimify slim --verify`, which installs what the package needs in a temporary directory, and only writes a smaller wheel if it still works. ([#71](https://github.com/valentincalomme/slimify/pull/71))
- Add `output`, `verify`, `python-version`, `comments` and `docstrings` to the GitHub Action, so that one step slims, compares and checks your wheels. ([#71](https://github.com/valentincalomme/slimify/pull/71))
- Add `--command` to `slimify verify` and `slimify slim --verify`, which runs your tests with both wheels, and fails if only the original one passes. ([#99](https://github.com/valentincalomme/slimify/pull/99))
- Add a suggestion to `slimify inspect` and `slimify check` for the setting that leaves unnecessary files out of the build. It works for Hatchling, uv, Poetry, PDM and Flit, and links to the guide for other backends. ([#104](https://github.com/valentincalomme/slimify/pull/104))
- Add advice to `slimify inspect` about symbols for debuggers in compiled code for Linux, and about files that are in a wheel more than once. ([#105](https://github.com/valentincalomme/slimify/pull/105))
- Add a warning in `slimify slim`, `check` and `inspect` for each pattern in `keep`, `remove` or `overrides` that matches no file, so that a typing mistake doesn't go unnoticed. ([#91](https://github.com/valentincalomme/slimify/pull/91))
- Add colour to the output, bars to `slimify inspect`, and a progress bar when something takes long. Only a terminal shows them, and `NO_COLOR` turns colours off. ([#72](https://github.com/valentincalomme/slimify/pull/72))

### Changed

- Remove more with `comments`: those in type stubs, except for type checkers, and TODOs and comments for tools inside a licence notice. So a slimmed wheel passes `check --forbid-comments` with the same kinds. ([#101](https://github.com/valentincalomme/slimify/pull/101))
- Build the wheel from the source distribution with `--build` and in the hook, as `uv build` and `python -m build` do, so that the check sees the wheel that you release. This takes longer. ([#103](https://github.com/valentincalomme/slimify/pull/103))
- Speed up slimming: files are compressed on several threads, and checking the code takes less time. The new wheel stays the same. ([#107](https://github.com/valentincalomme/slimify/pull/107))

### Fixed

- Fix the error for wheels in which the name of a file is damaged. They ended in a traceback. ([#102](https://github.com/valentincalomme/slimify/pull/102))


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
