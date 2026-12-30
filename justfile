# The only place where commands are written. CI and the git hooks call these too.

set windows-shell := ["powershell.exe", "-NoLogo", "-Command"]

# The oldest and newest supported version, and the one without a final release

oldest := "3.11"
newest := "3.15"
upcoming := "3.16"

# Runs in an environment of its own, and leaves .venv and uv.lock as they are

isolated := "uv run --isolated --no-default-groups --group test"
pytest := "pytest --doctest-modules -n auto --dist worksteal"

# List the commands
default:
    @just --list

# Set up .venv and the git hooks
[group("setup")]
install:
    uv sync
    uv run prek install --prepare-hooks

# Upgrade uv, just, all dependencies and the git hooks. Needs mise.
[group("setup")]
upgrade:
    mise upgrade --bump
    mise lock
    uv lock --upgrade
    uv sync
    uv run prek update

# Run the linters, type checker and tests
[group("check")]
check: lint typecheck test

# Run what CI runs, except for the other systems and Python versions
[group("check")]
ci: check changes docs build

# Run the linters
[group("check")]
lint:
    uv run ast-grep scan --rule ast-grep.yml src
    just --fmt --check
    uv run deptry src
    uv run ruff check --no-fix pyproject.toml src tests docs/commands.py
    uv run ruff format --check src tests docs/commands.py
    uv run prek run --all-files entry-name entry-text entry-added entry-deprecated entry-removed entry-fixed

# Run the type checker
[group("check")]
typecheck:
    uv run ty check src tests docs/commands.py

# Fix what the linter can fix, and format the code
[group("check")]
fix:
    just --fmt
    uv run ruff check --fix pyproject.toml src tests docs/commands.py
    uv run ruff format src tests docs/commands.py

# Check the messages of the commits that are not on main yet
[group("check")]
check-commits base="origin/main":
    uv run cz check --rev-range {{ quote(base + "..HEAD") }}

# Check the title of a pull request, which has the same format as a commit
[group("check")]
check-title title:
    uv run cz check --message={{ quote(title) }}

# Check that a branch adds or changes an entry for the changelog, or is a release
[group("check")]
check-change base="origin/main":
    uv run towncrier check --compare-with {{ quote(base) }}

# Check one commit message. The git hook calls this.
[private]
check-message file:
    @uv run cz check --commit-msg-file {{ quote(file) }}

# Run all tests, or some of them, such as `just test -k badge`
[group("test")]
test *args:
    uv run {{ pytest }} {{ if args == "" { "--cov" } else { "" } }} {{ args }}

# Run the fast tests, and check that they cover every line and branch
[group("test")]
coverage:
    uv run {{ pytest }} --cov --ignore=tests/e2e

# Run the property tests with thousands of new examples
[group("test")]
explore:
    uv run {{ pytest }} --hypothesis-profile=explore tests/test_properties.py tests/test_source.py::test_any_program_stays_the_same

# Run the tests on one Python version, such as 3.14
[group("test")]
test-on python *args:
    {{ isolated }} --python {{ python }} {{ pytest }} {{ args }}

# Run the tests on one Python version, without those that run other test suites
[group("test")]
test-quick python *args: (test-on python "-m 'not slow'" args)

# Run the tests with the lowest versions that pyproject.toml allows
[group("test")]
test-lowest *args:
    {{ isolated }} --python {{ oldest }} --resolution lowest-direct {{ pytest }} {{ args }}

# Run the tests with the newest versions that exist, instead of those in uv.lock
[group("test")]
test-highest *args:
    {{ isolated }} --python {{ newest }} --upgrade {{ pytest }} {{ args }}

# Run the tests on the upcoming Python, where using something deprecated is an error
[group("test")]
test-upcoming *args:
    {{ isolated }} --python {{ upcoming }} --upgrade {{ pytest }} -W error::DeprecationWarning -W error::PendingDeprecationWarning {{ args }}

# Run the tests on every supported version, and with the lowest and highest dependencies
[group("test")]
test-all: (test-on "3.11") (test-on "3.12") (test-on "3.13") (test-on "3.14") (test-on "3.15") test-lowest test-highest

# Build the documentation
[group("docs")]
docs:
    uv run zensical build --clean --strict
    @# The badge in the README reads site/badge.json, which is published with the documentation.
    uv build --wheel --clear
    uv run slimify badge dist/*.whl --format json -o site/badge.json

# Find dead links in the documentation, the README and the code, on the internet too
[group("docs")]
links: docs
    uv run lychee --remap "^https://valentincalomme.github.io/slimify file://{{ justfile_directory() }}/site" site README.md CONTRIBUTING.md 'src/slimify/*.py'

# Show the documentation while you work on it
[group("docs")]
serve-docs:
    uv run zensical serve

# Record the terminal for the README and the documentation. This needs VHS 2 and ffmpeg.
[group("docs")]
record:
    uv run vhs docs/demo.tape

# Build the package, and check how PyPI will show it
[group("release")]
build:
    uv build --clear
    uv run --group release twine check --strict dist/*

# Describe a change for the changelog, such as `just change added 12` for pull request 12
[group("release")]
change type pull="+":
    uv run towncrier create {{ pull }}.{{ type }}.md

# Show what the changelog will say about the next release
[group("release")]
changes:
    uv run towncrier build --draft --version next

# Set the version and date the changelog, such as `just release 0.1.0`. Publishes nothing.
[group("release")]
release version:
    uv run --group release bump-my-version bump --new-version {{ version }}
    {{ if version =~ "rc" { "" } else { 'uv run towncrier build --yes --version "$(uv run slimify --version)"' } }}

# Print what the changelog says about a version. A trial version is not in it yet.
[group("release")]
notes version:
    @{{ if version =~ "rc" { "uv run towncrier build --draft --version " + version } else { "cat CHANGELOG.md" } }} | awk '/^## / { found = $2 == "{{ version }}"; next } found { print; lines++ } END { exit !lines }'
