"""Colours, and the line that shows progress.

Text gets its colours when it is made, and loses them again if they can't be shown. That
is safe, because `printable` escapes the control characters of everything else.
"""

import ctypes
import os
import re
import sys
import threading
import time
from types import TracebackType
from typing import Self, TextIO

from slimify._progress import listen

COLOR = re.compile(r"\x1b\[\d+m")
BAR = re.compile(r"\x1b\[4\dm *\x1b\[49m *")

ERASE_LINE = "\r\x1b[2K"
# In a narrow window this cuts the line off, because one that wraps can't be erased
WRAP_OFF, WRAP_ON = "\x1b[?7l", "\x1b[?7h"

SPINNER = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
PROGRESS_WIDTH = 24
DELAY = 0.4  # Seconds. What is done sooner doesn't need a line that flashes by.
INTERVAL = 0.1


def bold(text: str) -> str:
    """Make a title or a name stand out."""
    return f"\x1b[1m{text}\x1b[22m"


def dim(text: str) -> str:
    """Make a remark stand out less."""
    return f"\x1b[2m{text}\x1b[22m"


def red(text: str) -> str:
    """Show that something is wrong."""
    return f"\x1b[31m{text}\x1b[39m"


def green(text: str) -> str:
    """Show that something is good."""
    return f"\x1b[32m{text}\x1b[39m"


def yellow(text: str) -> str:
    """Show that something can be better."""
    return f"\x1b[33m{text}\x1b[39m"


def cyan(text: str) -> str:
    """Tell sizes apart from the text around them."""
    return f"\x1b[36m{text}\x1b[39m"


def bar(share: float, width: int, *, warn: bool = False) -> str:
    """Return a bar in a column of this width, which only exists in colour."""
    # Spaces with a background, because not every terminal can show block characters
    filled = min(width, round(share * width))
    background = 43 if warn else 46
    return f"\x1b[{background}m{' ' * filled}\x1b[49m{' ' * (width - filled + 2)}"


def plain(text: str) -> str:
    """Return a text without its colours and bars.

    >>> plain(f"{bar(0.5, 10)}{bold(green('ok'))}")
    'ok'
    """
    return COLOR.sub("", BAR.sub("", text))


def printable(text: str) -> str:
    """Escape control characters, and characters that some terminals can't show."""
    return text.encode("unicode_escape").decode("ascii").replace("\\\\", "\\")


def is_terminal(stream: TextIO) -> bool:
    """Tell whether someone is looking, with a terminal that understands colours."""
    if not stream.isatty() or os.environ.get("TERM") == "dumb":
        return False
    return sys.platform != "win32" or _turn_on_windows_colors(stream)


def _turn_on_windows_colors(stream: TextIO) -> bool:
    """Ask the console of Windows to understand colours, and return whether it does."""
    # The numbers are in https://learn.microsoft.com/windows/console/setconsolemode
    kernel = vars(ctypes)["windll"].kernel32
    handle = kernel.GetStdHandle(-12 if stream is sys.stderr else -11)
    processed_output, wrap, colors = 1, 2, 4
    return bool(kernel.SetConsoleMode(handle, processed_output | wrap | colors))


def has_colors(stream: TextIO) -> bool:
    """Tell whether to print in colour, where NO_COLOR and FORCE_COLOR decide first."""
    if os.environ.get("NO_COLOR"):
        return False
    return bool(os.environ.get("FORCE_COLOR")) or is_terminal(stream)


def show(text: str, stream: TextIO) -> None:
    """Print a text, in colour if that is possible."""
    print(text if has_colors(stream) else plain(text), file=stream)


class ProgressLine:
    """One line at the bottom of a terminal, which disappears when the work is done.

    A thread draws it. So it also moves during a long step, and the work only has to
    say where it is.
    """

    def __init__(self, stream: TextIO) -> None:
        self.stream = stream
        self.state = ("", 0, 0)
        self.start = time.monotonic()
        self.is_drawn = False
        self.lock = threading.Lock()
        self.stopped = threading.Event()
        self.thread = threading.Thread(target=self._keep_drawing, daemon=True)
        self.listening = listen(self.update)

    def __enter__(self) -> Self:
        """Start to show what happens."""
        self.listening.__enter__()
        self.thread.start()
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Erase the line, also after an error, so that nothing is printed behind it."""
        self.stopped.set()
        self.thread.join()
        self._erase()
        self.listening.__exit__(kind, error, traceback)

    def update(self, label: str, done: int, total: int) -> None:
        """Remember what to show from now on."""
        self.state = (printable(label), done, total)

    def write(self, text: str) -> None:
        """Print something that stays, above the line."""
        with self.lock:
            self._erase()
            show(text, self.stream)

    def _keep_drawing(self) -> None:
        wait = DELAY
        while not self.stopped.wait(wait):
            wait = INTERVAL
            with self.lock:
                text = describe(*self.state, time.monotonic() - self.start)
                text = text if has_colors(self.stream) else plain(text)
                self.stream.write(f"{ERASE_LINE}{WRAP_OFF}{text}{WRAP_ON}")
                self.stream.flush()
                self.is_drawn = True

    def _erase(self) -> None:
        if self.is_drawn:
            self.stream.write(ERASE_LINE)
            self.stream.flush()
            self.is_drawn = False


def describe(label: str, done: int, total: int, seconds: float) -> str:
    """Return the line that shows how far something is.

    >>> plain(describe("Writing files", 30, 120, 2.0))
    '⠋ Writing files ━━━━━━────────────────── 25% 2s'
    >>> plain(describe("Asking pip", 0, 0, 0.1))
    '⠙ Asking pip 0s'
    """
    spinner = SPINNER[int(seconds / INTERVAL) % len(SPINNER)]
    parts = [cyan(spinner), label]
    if total:
        filled = PROGRESS_WIDTH * done // total
        parts += [
            f"{green('━' * filled)}{dim('─' * (PROGRESS_WIDTH - filled))}",
            f"{100 * done // total}%",
        ]
    return " ".join([*parts, dim(f"{seconds:.0f}s")])
