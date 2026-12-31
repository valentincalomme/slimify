"""Find what compiled code only holds for debuggers and profilers.

This reads the format of Linux (ELF), as in
https://refspecs.linuxfoundation.org/elf/gabi4+/contents.html
"""

import struct
from collections.abc import Iterator
from typing import NamedTuple

MAGIC = b"\x7fELF"
# A program and a library. In a file that still has to be linked, the linker needs the
# symbols.
FINISHED = frozenset({2, 3})
NO_DATA = 8
LOADED = 2

DEBUG_SECTIONS = (".debug", ".zdebug", ".gdb_index", ".gnu.debuglto_", ".stab")
# Python finds the functions that it needs through .dynsym and .dynstr, which stay.
SYMBOL_SECTIONS = frozenset({".symtab", ".strtab"})


class _Section(NamedTuple):
    name: int
    type: int
    flags: int
    offset: int
    size: int


def find_symbols(data: bytes) -> bytes:
    """Return the parts of a compiled file that running it never uses.

    These are the same parts that `strip` removes. They are empty for a file that has
    none, that is damaged, or that is not for Linux.
    """
    try:
        ranges = sorted(_symbol_ranges(data))
    except (struct.error, IndexError, OverflowError):
        return b""
    found = bytearray()
    done = 0
    for start, end in ranges:
        # In a damaged file, sections can overlap. Counting those bytes once also
        # keeps such a file from filling the memory.
        found += data[max(start, done) : end]
        done = max(done, end)
    return bytes(found)


def _symbol_ranges(data: bytes) -> Iterator[tuple[int, int]]:
    if not data.startswith(MAGIC):
        return
    order = "<" if data[5] == 1 else ">"
    if data[4] == 1:
        header, section = f"{order}16xH14xI10xHHH", f"{order}IIIxxxxII"
    else:
        header, section = f"{order}16xH22xQ10xHHH", f"{order}IIQxxxxxxxxQQ"
    kind, table, entry_size, count, names_index = struct.unpack_from(header, data)
    if kind not in FINISHED:
        return
    sections = [
        _Section(*struct.unpack_from(section, data, table + index * entry_size))
        for index in range(count)
    ]
    # A file without a list of sections has no names either.
    names = sections[names_index]
    for index, part in enumerate(sections):
        start = names.offset + part.name
        name = data[start : data.find(b"\0", start)].decode(errors="replace")
        if (
            # Some linkers keep the names of the sections in .strtab too.
            index != names_index
            and part.type != NO_DATA
            and not part.flags & LOADED
            and (name.startswith(DEBUG_SECTIONS) or name in SYMBOL_SECTIONS)
        ):
            yield part.offset, part.offset + part.size
