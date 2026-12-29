# Contributing

You need [uv](https://docs.astral.sh/uv/) 0.14 or later and [just](https://just.systems). `uv tool install rust-just` installs just. uv downloads every version of Python that you don't have yet. [prek](https://prek.j178.dev) runs the git hooks, and `just install` sets it up.

| Command | What it does |
| --- | --- |
| `just` | List all commands |
| `just install` | Set up `.venv` and the git hooks |
| `just check` | Run the linters, type checker and tests |
| `just coverage` | Run the fast tests, and check that they cover every line and branch |
| `just fix` | Fix what the linter can fix, and format the code |
| `just docs` | Build the documentation |
| `just test-on 3.14` | Run the tests on one version of Python |
| `just test-lowest` | Run the tests on the oldest Python, with the lowest versions that `pyproject.toml` allows |
| `just test-highest` | Run the tests on the newest Python, with the newest versions that exist |
| `just test-all` | Run the tests on every supported version, and with the lowest and highest dependencies |
| `just test-upcoming` | Run the tests on the Python that is still in development |

`just test` and the commands that start with it, except `test-all`, also take options for pytest, as in `just test-on 3.14 -k badge`. CI calls the same commands.

`test-on`, `test-lowest`, `test-highest`, `test-all` and `test-upcoming` use an environment of their own. They don't change `.venv` or `uv.lock`.

## Tests

The tests have to cover every line and every branch, and `just coverage` fails below 100%. Tests that install wheels or start other test suites are left out of that, so the fast tests have to do it by themselves. If a line can't be reached, remove it instead of excluding it.

Covered code is not always tested code. These find what coverage misses:

| Command | What it does | When |
| --- | --- | --- |
| `just explore` | Runs the property tests with 5,000 new examples each | After changing what they test, and every week in CI |
| `just mutate 'slimify._trim*'` | Changes the code in small ways, and shows how often a test fails because of it | After writing code with many conditions |
| `just mutate` | The same for all code. It fails if the tests catch less than 95%, and takes about half an hour | Every week in CI |

**Property tests** are in `tests/test_properties.py`. [Hypothesis](https://hypothesis.readthedocs.io) makes up input and looks for an example that breaks a rule. Add one when you can say what is always true, such as "a slimmed wheel holds everything that the report doesn't mention", or when there is something to compare with, such as pip. When it finds a bug, add that example to an ordinary test too. Pull requests use the same examples each time, so they never fail by chance.

**Mutation tests** use [mutmut](https://mutmut.readthedocs.io). After a run, `uv run mutmut browse` shows the changes that no test noticed. Write a test for each one that would matter to a user. Some change nothing that anyone can see, which is why the limit is not 100%.

**Output** of the commands is in `tests/output`. After a change, run `UPDATE_EXAMPLES=1 just test tests/test_cli_output.py tests/usage`, and read the difference before you commit it.

## When a new Python comes out

1. In the `justfile`, add the version to `test-all`, change `newest`, and set `upcoming` to the next one.
2. Add it to the classifiers in `pyproject.toml` and to the versions in `.github/workflows/ci.yml`.
