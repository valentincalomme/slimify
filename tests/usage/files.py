"""Write the files that the examples start from: wheels, and settings if any."""

import hashlib
import shutil
from collections.abc import Generator, Mapping
from contextlib import contextmanager
from pathlib import Path

from tests.demo import build_package, build_wheel, retag_wheel
from tests.elf import build_elf
from tests.server import serve

HERE = Path(__file__).parent

# Makes help for each command from its docstring.
SHELL = """\
from greetings.core import greet


def summary(function):
    return function.__doc__.splitlines()[0]


HELP = {"greet": summary(greet)}
"""

# Reads a docstring too, but only when someone asks for help.
HELPER = """\
def describe(function):
    return function.__doc__ or ""
"""

HELPER_TEST = """\
from greetings.core import greet
from greetings.helper import describe


def test_help():
    assert describe(greet)
"""

# Each system has its own way to play a sound.
SOUND = """\
import subprocess
import sys

if sys.platform == "win32":
    import winsound

    def play(path):
        winsound.PlaySound(str(path), winsound.SND_FILENAME)

    def beep():
        winsound.MessageBeep(winsound.MB_ICONASTERISK)

else:
    PLAYERS = {"darwin": ["afplay", "--volume", "1"], "linux": ["aplay", "--quiet"]}

    def play(path):
        command = PLAYERS.get(sys.platform)
        if command is None:
            raise NotImplementedError(f"no player is known for {sys.platform}")
        subprocess.run([*command, str(path)], check=True)

    def beep():
        print(end="\\a", flush=True)
"""

LANGUAGES = ("de", "es", "it", "pl", "pt", "sv")
NEXT = {
    "greetings/cli.py": "from greetings.core import greet\n\nmain = greet\n",
    **{
        f"greetings/languages/{code}.json": f'{{"language": "{code}"}}\n'
        for code in LANGUAGES
    },
}


# The tests of the package grew with each release. Nobody noticed without a chart.
RELEASES = {"1.0": "2026-01-02", "1.1": "2026-03-19", "1.2": "2026-07-06"}


@contextmanager
def serve_releases(directory: Path) -> Generator[str]:
    """Run an index with releases of the example, and return its address."""
    with serve() as index:
        for n, (version, date) in enumerate(RELEASES.items()):
            data = {f"greetings/tests/data_{i}.bin": noise(1500 * n) for i in range(n)}
            index.add_all({build_wheel(directory, {**NEXT, **data}, version): date})
        yield index.url


def find_packages(directory: Path) -> Mapping[str, str]:
    """Return the variables that make pip use the packages of the examples."""
    packages = (directory / "packages").resolve()
    return {"PIP_NO_INDEX": "1", "PIP_FIND_LINKS": str(packages)}


def noise(size: int) -> bytes:
    """Return bytes that look random, so that they stay as large when compressed."""
    return hashlib.shake_128(b"noise").digest(size)


def prepare(directory: Path, *settings: str) -> None:
    """Fill a directory."""
    build_wheel(directory / "dist")
    # The start of a source distribution, for the page about problems.
    (directory / "dist" / "greetings-1.0.tar.gz").write_bytes(b"\x1f\x8b")
    build_wheel(directory / "shell", {"greetings/shell.py": SHELL})
    # The compiler left the names of its variables in, and there is a link to a library.
    fast = build_elf(
        {
            ".text": noise(6000),
            ".debug_info": noise(9000),
            ".symtab": noise(1000),
        }
    )
    library = build_elf({".text": noise(3000)})
    build_wheel(
        directory / "fast",
        {
            "greetings/fast.so": fast,
            "greetings/libwords.so": library,
            "greetings/libwords.so.2": library,
        },
    )
    build_wheel(directory / "helper", {"greetings/helper.py": HELPER})
    # The same wheel, for every system and for one.
    sound = {"greetings/sound.py": SOUND}
    build_wheel(directory / "every", sound)
    retag_wheel(build_wheel(directory / "windows", sound), "py3-none-win_amd64")
    (directory / "tests").mkdir()
    (directory / "tests" / "test_help.py").write_text(HELPER_TEST, encoding="utf-8")
    # The release before, and the next one with more languages and a shorter command.
    build_wheel(directory / "packages")
    build_wheel(directory / "next", NEXT, "1.1")
    # A web shop, with the packages that it needs.
    build_package(
        directory / "shop",
        "shop",
        30_000,
        ["payments", "reports", "dates", "translations; extra == 'languages'"],
    )
    for name, size, requires in [
        ("payments", 80_000, ["dates", "crypto"]),
        ("reports", 200_000, ["dates", "tables"]),
        ("dates", 300_000, []),
        ("crypto", 900_000, []),
        ("tables", 4_000_000, []),
        ("translations", 50_000, []),
    ]:
        build_package(directory / "packages", name, size, requires)
    for name in settings:
        shutil.copy(HERE / name, directory)
