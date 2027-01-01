"""Open a shell where every example of the documentation works.

The recordings of the terminal are made in it. To try an example yourself, run
`uv run python -m tests.usage.shell`, and leave with `exit`.
"""

import os
import subprocess
import tempfile
from pathlib import Path

from tests.usage.files import find_packages, prepare, serve_releases

# The scripts of the recordings wait for a line that ends with `>`. This one is green.
PROMPT = r"\[\e[32m\]> \[\e[0m\]"


def main() -> None:
    """Keep the files of the examples until the shell closes."""
    with (
        tempfile.TemporaryDirectory() as name,
        serve_releases(Path(name, "releases")) as url,
    ):
        directory = Path(name)
        prepare(directory)
        variables = {"PIP_INDEX_URL": url, "PS1": PROMPT, **find_packages(directory)}
        subprocess.run(
            # The settings of whoever runs this would show in a recording.
            ["bash", "--noprofile", "--norc"],
            cwd=directory,
            env={**os.environ, **variables},
            check=False,
        )


if __name__ == "__main__":
    main()
