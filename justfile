# The only place where commands are written. CI and the git hooks call these too.

set windows-shell := ["powershell.exe", "-NoLogo", "-Command"]

# The oldest and newest supported version, and the one without a final release

oldest := "3.11"
newest := "3.15"
upcoming := "3.16"

# Runs in an environment of its own, and leaves .venv and uv.lock as they are

isolated := "uv run --isolated --no-default-groups --group test"
pytest := "pytest --doctest-modules -n auto"

# List the commands
default:
    @just --list

# Set up .venv and the git hooks
[group("setup")]
install:
    uv sync
    uv run prek install --prepare-hooks

# Upgrade all dependencies and git hooks
[group("setup")]
upgrade:
    uv lock --upgrade
    uv sync
    uv run prek update

# Run the linters, type checker and tests
[group("check")]
check: lint typecheck test

# Run what CI runs, except for the other systems and Python versions
[group("check")]
ci: check docs build

# Run the linters
[group("check")]
lint:
    just --fmt --check
    uv run lint-imports
    uv run ruff check --no-fix --preview src tests
    uv run ruff format --check src tests

# Run the type checker
[group("check")]
typecheck:
    uv run ty check src tests

# Fix what the linter can fix, and format the code
[group("check")]
fix:
    just --fmt
    uv run ruff check --fix --preview src tests
    uv run ruff format src tests

# Run all tests, or some of them, such as `just test -k badge`
[group("test")]
test *args:
    uv run {{ pytest }} {{ if args == "" { "--cov" } else { "" } }} {{ args }}

# Run the fast tests, and check that they cover every line and branch
[group("test")]
coverage:
    uv run {{ pytest }} --cov --ignore=tests/e2e

# Check that the tests notice small changes to the code, everywhere or in some places, such as `just mutate 'slimify._trim*'`
[group("test")]
mutate *names:
    uv run mutmut run {{ names }}
    uv run mutmut export-cicd-stats
    uv run python scripts/mutation.py {{ if names == "" { "95" } else { "0" } }}

# Run the property tests with thousands of new examples
[group("test")]
explore:
    uv run {{ pytest }} --hypothesis-profile=explore tests/test_properties.py tests/test_source.py::test_any_program_stays_the_same

# Run the tests on one Python version, such as 3.14
[group("test")]
test-on python *args:
    {{ isolated }} --python {{ python }} {{ pytest }} {{ args }}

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

# Build the documentation, and test the examples that need tools the isolated tests lack
[group("docs")]
docs:
    uv run pytest tests/usage/test_concise.py tests/usage/test_stubs.py
    uv run mkdocs build --strict

# Show the documentation while you work on it
[group("docs")]
serve-docs:
    uv run mkdocs serve

# Build the package
[group("release")]
build:
    uv build

# Upload the package to PyPI
[group("release")]
publish: build
    uvx twine upload dist/*
