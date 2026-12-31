"""Tests for finding the symbols in compiled code."""

import pytest

from slimify._compiled import find_symbols
from tests.elf import build_elf

# Bytes 40 to 47 say where the list of sections starts.
LIBRARY = build_elf({".symtab": b"x"})
FAR_AWAY = LIBRARY[:40] + b"\xff" * 8 + LIBRARY[48:]


class TestSymbols:
    """Only what no program reads while it runs counts."""

    @pytest.mark.parametrize("order", ["<", ">"], ids=["little", "big"])
    @pytest.mark.parametrize("bits", [32, 64])
    def test_are_found_on_every_processor(self, bits: int, order: str) -> None:
        """Processors differ in the size of numbers, and in the order of their bytes."""
        sections = {".text": b"code", ".debug_info": b"lines", ".symtab": b"names"}
        library = build_elf(sections, bits=bits, order=order)
        assert find_symbols(library) == b"linesnames"

    @pytest.mark.parametrize(
        "name",
        [
            ".debug_str",
            ".zdebug_info",
            ".gdb_index",
            ".gnu.debuglto_.debug_info",
            ".stabstr",
            ".symtab",
            ".strtab",
        ],
    )
    def test_have_several_names(self, name: str) -> None:
        """Compilers have changed how they store them over the years."""
        assert find_symbols(build_elf({name: b"x"})) == b"x"

    @pytest.mark.parametrize("name", [".text", ".dynsym", ".dynstr", ".comment"])
    def test_do_not_include_what_is_needed(self, name: str) -> None:
        """Python finds the functions of a module in .dynsym."""
        assert find_symbols(build_elf({name: b"x"})) == b""


class TestFilesWithoutSymbols:
    """In doubt there is nothing to report."""

    @pytest.mark.parametrize(
        "data",
        [
            pytest.param(b"", id="empty"),
            pytest.param(b"MZ" + bytes(100), id="for Windows"),
            pytest.param(b"\x7fELF", id="only the start"),
            pytest.param(build_elf({".symtab": b"x"})[:-60], id="cut off"),
            pytest.param(FAR_AWAY, id="an offset that is too large"),
            pytest.param(build_elf({".symtab": b"x"}, kind=1), id="still to be linked"),
            pytest.param(build_elf({".bss": b"x"}), id="nothing in the file"),
        ],
    )
    def test_give_nothing(self, data: bytes) -> None:
        """Damaged files don't stop the rest of the report."""
        assert find_symbols(data) == b""

    def test_names_of_sections_are_not_symbols(self) -> None:
        """Some linkers put both in one place, and `strip` leaves that too."""
        library = build_elf({".symtab": b"x"}, names=".strtab")
        assert find_symbols(library) == b"x"
