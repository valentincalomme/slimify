"""Small compiled files for Linux, without a compiler."""

import struct
from collections.abc import Mapping


def build_elf(
    sections: Mapping[str, bytes],
    *,
    bits: int = 64,
    order: str = "<",
    kind: int = 3,
    names: str = ".shstrtab",
) -> bytes:
    """Return a library with these sections, and one with their names at the end.

    `.text` and what starts with `.dyn` is loaded when it runs, and `.bss` has no data
    in the file. It holds no real code, so it can't be loaded.
    """
    table = b"\0"
    data = bytearray(64)
    rows = [(0, 0, 0, 0, 0)]
    for name, content in [*sections.items(), (names, b"")]:
        start = len(table)
        table += name.encode() + b"\0"
        body = table if name == names else content
        loaded = 2 if name.startswith((".text", ".dyn")) else 0
        rows.append((start, 8 if name == ".bss" else 1, loaded, len(data), len(body)))
        if name != ".bss":
            data += body
    row = f"{order}IIIIIIIIII" if bits == 32 else f"{order}IIQQQQIIQQ"
    start = f"{order}HHIIIIIHHHHHH" if bits == 32 else f"{order}HHIQQQIHHHHHH"
    header = (kind, 62, 1, 0, 0, len(data), 0, 64, 0, 0)
    header += (struct.calcsize(row), len(rows), len(rows) - 1)
    identity = b"\x7fELF" + bytes([bits // 32, 1 if order == "<" else 2, 1])
    packed = identity.ljust(16, b"\0") + struct.pack(start, *header)
    data[: len(packed)] = packed
    for name, type_, flags, offset, size in rows:
        data += struct.pack(row, name, type_, flags, 0, offset, size, 0, 0, 1, 0)
    return bytes(data)
