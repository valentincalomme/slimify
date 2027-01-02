"""Shows which settings are in use, for `slimify config`."""

import json
import platform
import urllib.parse
import zlib
from collections.abc import Iterable, Mapping

from slimify import __version__
from slimify._code import AUTOMATIC
from slimify._log import HIDDEN, redact
from slimify.settings import (
    ADDRESSES,
    KEYS,
    NONE,
    OVERRIDABLE,
    OVERRIDES,
    Settings,
)

PRINTABLE = range(ord(" "), ord("~") + 1)
SHORT_CODE = 4


def format_settings(settings: Settings) -> str:
    """Return the settings as a settings file, with where each of them comes from.

    Whoever gets this text can save it as `slimify.toml` and have the same settings, so
    it has to stay valid TOML. It is meant for public places, so it holds no passwords.
    """
    lines = [_environment(), ""]
    for key, name in KEYS.items():
        value = getattr(settings, name)
        if value is None:
            # TOML has no way to say this. Only the defaults can be None.
            lines.append(f"# {key} is not set")
            continue
        source = _source(settings, key) or "  # default"
        line = f"{key} = {_show(key, value)}{source}{_losers(settings, key)}"
        if name == "code" and NONE not in settings.code:
            line += f", {' and '.join(sorted(AUTOMATIC))} are automatic"
        lines.append(line)

    for override in settings.overrides:
        lines += ["", f"[[{OVERRIDES}]]{_source(settings, OVERRIDES)}"]
        given: Mapping[str, object] = {
            "files": override.files,
            **{key: getattr(override, name) for key, name in OVERRIDABLE.items()},
        }
        lines += [f"{k} = {_format(v)}" for k, v in given.items() if v is not None]
    return "\n".join(lines)


def _source(settings: Settings, key: str) -> str:
    origin = settings.origins.get(key)
    return f"  # from {_escape(origin)}" if origin else ""


def _losers(settings: Settings, key: str) -> str:
    """Return which values the one in use replaces, on the same line."""
    others = [
        f"{_show(key, other.value)} from {_escape(other.origin)}"
        for other in settings.replaced.get(key, ())
    ]
    return f", replaces {' and '.join(others)}" if others else ""


def _show(key: str, value: object) -> str:
    return _format(hide_address(str(value)) if key in ADDRESSES else value)


def _environment() -> str:
    """Return what else decides how a wheel comes out."""
    python = f"{platform.python_implementation()} {platform.python_version()}"
    system = f"{platform.system()} {platform.machine()}"
    # The same content can take another size with another version of zlib.
    versions = f"slimify {__version__}, {python} on {system}, zlib"
    return f"# {versions} {zlib.ZLIB_RUNTIME_VERSION}"


def hide_address(address: str) -> str:
    """Keep only the server of an address, since any other part can be a secret.

    Some indexes put a token in the path instead of in front of the server. If it isn't
    clear where the server is, because a password isn't encoded, that is left out too.

    >>> hide_address("https://me:secret@example.org/token/simple")
    'https://example.org/****'
    """
    try:
        parts = urllib.parse.urlsplit(address)
    except ValueError:
        # Python 3.16 refuses more of these than older versions. The error is not shown,
        # because it can hold a part of the password.
        return f"https://{HIDDEN}/{HIDDEN}"
    server = parts.netloc.rpartition("@")[2]
    if address.count("@") > 1 or address.count("@") != parts.netloc.count("@"):
        server = HIDDEN
    return f"{parts.scheme}://{server}/{HIDDEN}"


def _format(value: object) -> str:
    if isinstance(value, Iterable) and not isinstance(value, str):
        return f"[{', '.join(map(_format, value))}]"
    if isinstance(value, str):
        return f'"{_escape(redact(value))}"'
    return json.dumps(value)


def _escape(text: str) -> str:
    """Escape text for TOML, and leave no characters that some terminals can't show."""
    return "".join(map(_escape_character, text))


def _escape_character(character: str) -> str:
    if character in {'"', "\\"}:
        return f"\\{character}"
    if ord(character) in PRINTABLE:
        return character
    code = f"{ord(character):x}"
    return f"\\u{code:0>4}" if len(code) <= SHORT_CODE else f"\\U{code:0>8}"
