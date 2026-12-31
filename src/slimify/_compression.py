"""Compress files on several threads, and write them to a zip file."""

import zlib
from collections import deque
from collections.abc import Generator, Iterable
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from typing import BinaryIO
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo

# The highest level isn't always the best. Python on Windows compresses with zlib-ng
# since 3.14, where small files can get larger with it. If they are equal, 9 wins.
LEVELS = (9, 6)
# How many bytes can wait for their turn, so a huge wheel doesn't have to fit in memory
MOST_WAITING = 64_000_000

# Says in a zip file that the name of a file is in UTF-8
UTF8_NAME = 1 << 11


@dataclass(frozen=True)
class CompressedFile:
    """What goes into a zip file, except for the name and other metadata."""

    size: int
    """Size before, in bytes."""
    checksum: int
    """The CRC-32 of the original data."""
    data: bytes


def compress(files: Iterable[bytes]) -> Generator[CompressedFile]:
    """Yield each file in the smallest way, in the same order.

    >>> [file.size for file in compress([b"x" * 1000, b""])]
    [1000, 0]
    """
    waiting: deque[tuple[bytes, list[Future[bytes]]]] = deque()
    total = 0
    # Threads are enough, because zlib lets the others run while it works.
    pool = ThreadPoolExecutor()
    try:
        for file in files:
            # Each level is a task of its own, so one large library can use two threads.
            waiting.append((file, [pool.submit(_deflate, file, n) for n in LEVELS]))
            total += len(file)
            while total > MOST_WAITING:
                total -= len(waiting[0][0])
                yield _finish(*waiting.popleft())
        while waiting:
            yield _finish(*waiting.popleft())
    finally:
        # After an error or Ctrl+C, nobody needs what is still waiting.
        pool.shutdown(cancel_futures=True)


def _deflate(data: bytes, level: int) -> bytes:
    compressor = zlib.compressobj(level, wbits=-zlib.MAX_WBITS)
    return compressor.compress(data) + compressor.flush()


def _finish(data: bytes, results: Iterable[Future[bytes]]) -> CompressedFile:
    smallest = min((result.result() for result in results), key=len)
    # Compressing nothing takes two bytes.
    return CompressedFile(len(data), zlib.crc32(data), smallest if data else b"")


def write_compressed(
    file: BinaryIO, archive: ZipFile, entry: ZipInfo, content: CompressedFile
) -> None:
    """Add a file to the archive that is being written to `file`.

    `ZipFile` can only write what it compresses itself, which would do the slowest part
    again. The attributes used here are public, but not documented. So a test compares
    the result with that of `ZipFile.writestr`.
    """
    # Newer ways to compress are smaller, but not every installer can read them.
    entry.compress_type = ZIP_DEFLATED if content.size else ZIP_STORED
    entry.file_size, entry.compress_size = content.size, len(content.data)
    entry.CRC = content.checksum
    # Without this, some versions of Python use a much older encoding for a few letters.
    entry.flag_bits = 0 if entry.filename.isascii() else UTF8_NAME
    entry.header_offset = file.tell()
    file.write(entry.FileHeader())
    file.write(content.data)
    archive.filelist.append(entry)
    archive.start_dir = file.tell()
