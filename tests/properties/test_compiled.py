"""Rules for reading compiled code, also when it is damaged."""

from hypothesis import given
from hypothesis import strategies as st

from slimify._compiled import find_symbols
from tests.elf import build_elf

LIBRARY = build_elf({".text": b"code", ".debug_info": b"lines", ".symtab": b"names"})


class TestDamagedFiles:
    """Wheels come from the internet, so a file in one can hold anything."""

    @given(
        st.dictionaries(
            st.integers(4, len(LIBRARY) - 1), st.integers(0, 255), max_size=8
        )
    )
    def test_never_give_more_than_they_hold(self, changes: dict[int, int]) -> None:
        """Sections that overlap could otherwise fill the memory."""
        data = bytearray(LIBRARY)
        for position, value in changes.items():
            data[position] = value
        assert len(find_symbols(bytes(data))) <= len(data), "a byte counts twice"
