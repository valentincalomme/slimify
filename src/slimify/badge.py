"""Make a badge that shows how large a wheel is, and how much smaller it became."""

import json
from urllib.parse import quote

from slimify.settings import format_size

__all__ = ["badge_json", "badge_markdown"]

LABEL = "slimify"
COLOR = "brightgreen"
LINK = "https://github.com/valentincalomme/slimify"


def badge_markdown(size: int, new_size: int) -> str:
    """Return a badge to paste in a README, as Markdown.

    >>> badge_markdown(1000, 770).split("]")[0]
    '[![slimify: 770 B (23% smaller)'
    """
    message = _message(size, new_size)
    image = f"https://img.shields.io/badge/{LABEL}-{quote(message, safe='')}-{COLOR}"
    return f"[![{LABEL}: {message}]({image})]({LINK})"


def badge_json(size: int, new_size: int) -> str:
    """Return a badge as JSON, in the format that shields.io reads from a URL."""
    message = _message(size, new_size)
    badge = {"schemaVersion": 1, "label": LABEL, "message": message, "color": COLOR}
    return json.dumps(badge, indent=2)


def _message(size: int, new_size: int) -> str:
    return f"{format_size(new_size)} ({_savings(size, new_size)})"


def _savings(size: int, new_size: int) -> str:
    # Rounded down, so that a badge never promises too much.
    percent = 100 * (size - new_size) // size
    if percent > 0:
        return f"{percent}% smaller"
    return "<1% smaller" if new_size < size else "nothing to remove"
