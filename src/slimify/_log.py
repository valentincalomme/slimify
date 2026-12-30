"""What the log needs: running other programs, and hiding passwords."""

import logging
import re
import subprocess
import time
from collections.abc import Mapping, Sequence

_LOG = logging.getLogger(__name__)

HIDDEN = "****"
# A password can hold any of these characters if someone forgot to encode it, so this
# hides too much rather than too little.
USER = re.compile(
    r"(?<=://)(?:[^\s/@]*:\S*|[^\s/]*)@"
    # The same for an address where someone forgot https://. The limits keep this fast.
    r"|\b[^\s/:@'\"]{1,100}:[^\s/@'\"][^\s@'\"]{0,2000}@"
)
QUERY = re.compile(r"(://[^\s?#'\"<>]*\?)[^\s#'\"<>]+")


def redact(text: str) -> str:
    """Hide what can be a password in the addresses in a text.

    >>> redact("from https://me:secret@example.org/simple?token=abc")
    'from https://****@example.org/simple?****'
    """
    return QUERY.sub(rf"\1{HIDDEN}", USER.sub(f"{HIDDEN}@", text))


def run(
    command: str | Sequence[str], env: Mapping[str, str] | None = None
) -> tuple[int, str]:
    """Run a program, and return its exit code and everything that it printed.

    Text runs in a shell, and a list doesn't. The environment is never logged, because
    it is a usual place for passwords.
    """
    shown = command if isinstance(command, str) else subprocess.list2cmdline(command)
    _LOG.debug("running: %s", redact(shown))
    start = time.perf_counter()
    result = subprocess.run(
        command,
        shell=isinstance(command, str),
        # There is nobody to answer a question, so it should not wait for that.
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        env=env,
        check=False,
    )
    output = result.stdout.decode(errors="replace").strip()
    seconds = time.perf_counter() - start
    _LOG.debug(
        "exit code %d after %.1f seconds%s",
        result.returncode,
        seconds,
        f", with this output:\n{redact(output)}" if output else ", without output",
    )
    return result.returncode, output
