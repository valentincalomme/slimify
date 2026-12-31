"""Build the wheel of a project, with a build tool that is installed."""

import importlib.util
import shutil
import sys
from pathlib import Path

from slimify._log import run
from slimify._progress import step


class BuildError(Exception):
    """The project could not be built."""


def build_wheel(project: Path, directory: Path) -> Path:
    """Build a wheel in a directory that is empty, and return its path.

    Uses `build` if it is installed next to slimify, and otherwise `uv`.
    """
    # Without --wheel, both build the wheel from the source distribution, as they do for
    # a release. That takes longer, but a wheel straight from the project can have files
    # that the released one doesn't have, or the other way around.
    found = importlib.util.find_spec("build")
    # Without an origin it is only a directory called build, as setuptools makes.
    if found is not None and found.origin is not None:
        command = [sys.executable, "-m", "build", "--outdir", str(directory)]
    elif uv := shutil.which("uv"):
        command = [uv, "build", "--out-dir", str(directory)]
    else:
        msg = "--build needs a tool to build with, install build or uv"
        raise BuildError(msg)

    step("Building the wheel")
    code, output = run([*command, str(project)])
    wheels = list(directory.glob("*.whl"))
    if code or len(wheels) != 1:
        msg = f"the wheel could not be built:\n{output}"
        raise BuildError(msg)
    return wheels[0]
