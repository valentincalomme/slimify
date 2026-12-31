"""A build hook for Hatchling, which slims a wheel right after it is built.

Only Hatchling loads this module, through the entry point in pyproject.toml. So it can
import Hatchling, which is not a dependency of slimify.
"""

import contextlib
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from hatchling.builders.config import BuilderConfig
from hatchling.builders.hooks.plugin.interface import BuildHookInterface
from hatchling.plugin import hookimpl

from slimify.cli import main

# Hatchling reads these from the table of any hook.
OPTIONS_OF_HATCH = {
    "dependencies",
    "enable-by-default",
    "require-runtime-dependencies",
    "require-runtime-features",
}


class SlimifyBuildHook(BuildHookInterface[BuilderConfig]):
    """Replaces each wheel by a smaller one, with the settings of the project."""

    PLUGIN_NAME = "slimify"

    # Hatchling passes three arguments, whether a hook needs them or not.
    # ruff: ignore[unused-method-parameter]
    def finalize(
        self, version: str, build_data: Mapping[str, Any], artifact_path: str
    ) -> None:
        """Slim what was built, unless it is an sdist or an editable installation."""
        if self.target_name != "wheel" or version == "editable":
            return
        wheel = Path(artifact_path)
        if unknown := sorted(self.config.keys() - OPTIONS_OF_HATCH):
            self._stop(wheel, f"put {', '.join(unknown)} in [tool.slimify] instead")
        # The command already reads the settings, reports the result and explains
        # errors. It looks for settings in the current directory. Standard output is
        # for the program that builds, so Hatchling doesn't print there either.
        with contextlib.chdir(self.root), contextlib.redirect_stdout(sys.stderr):
            code = main(["slim", "--in-place", str(wheel)])
        if code:
            self._stop(wheel, "the wheel could not be slimmed")

    def _stop(self, wheel: Path, reason: str) -> None:
        """Fail the build, and leave no wheel that looks as if it is finished."""
        wheel.unlink()
        self.app.abort(f"slimify: {reason}")


@hookimpl
def hatch_register_build_hook() -> type[SlimifyBuildHook]:
    """Tell Hatchling which hook this is."""
    return SlimifyBuildHook
