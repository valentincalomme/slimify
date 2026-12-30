"""Tests for trimming docstrings."""

import inspect

import pytest

from slimify._trim import trim_docstring, trim_text

SECTIONS = {
    "google": """
        Args:
            name: Who to greet,
                on two lines.

            language: After a blank line.

        Returns:
            The greeting.
    """,
    "numpy": """
        Parameters
        ----------
        name : str
            Who to greet.

        Returns
        -------
        str
            The greeting.
    """,
    "sphinx": """
        :param name: Who to greet,
            on two lines.
        :param str language: A code.
        :type name: str
        :returns: The greeting.
        :raises ValueError: Sometimes.
    """,
}


class TestSections:
    """Parts about parameters and results repeat what the signature says."""

    @pytest.mark.parametrize("style", SECTIONS)
    def test_go_in_every_style(self, style: str) -> None:
        """The description stays, and each style of section goes."""
        description = "Greet someone.\n\n        In a friendly way."
        text = f"{description}\n{SECTIONS[style]}"
        assert trim_text(text, ["sections"]) == description

    @pytest.mark.parametrize("style", ["google", "sphinx"])
    def test_end_where_other_text_starts(self, style: str) -> None:
        """Trimming goes on where the section ends, not at the end of the docstring."""
        example = "        Example:\n            greet('Ada')"
        text = f"Greet someone.\n{SECTIONS[style].rstrip()}\n\n{example}\n"
        assert trim_text(text, ["sections"]) == f"Greet someone.\n\n{example}"

    def test_with_notes_stay(self) -> None:
        """Unlike the others, they say something that the signature doesn't."""
        text = inspect.cleandoc(
            """Greet.

            Returns
            -------
            str

            Notes
            -----
            Friendly.
            """
        )
        assert trim_text(text, ["sections"]) == "Greet.\n\nNotes\n-----\nFriendly."

    @pytest.mark.parametrize(
        ("before", "after"),
        [
            pytest.param(
                "Add.\n\nReturns\n-------\nNotes\n-----\nFast.",
                "Add.\n\nNotes\n-----\nFast.",
                id="before another section",
            ),
            pytest.param("Add.\n\nReturns\n-------", "Add.", id="at the end"),
        ],
    )
    def test_can_be_empty_in_numpy_style(self, before: str, after: str) -> None:
        """An empty section ends where the next one starts, or with the docstring."""
        assert trim_text(before, ["sections"]) == after

    def test_can_be_one_line_in_google_style(self) -> None:
        """What comes right after it stays."""
        text = "Add.\n\nReturns:\n    One.\nFast.\n:returns: One.\nReally."
        assert trim_text(text, ["sections"]) == "Add.\n\nFast.\nReally."

    @pytest.mark.parametrize(
        "text",
        [
            pytest.param("Greet someone.", id="summary only"),
            pytest.param(
                "Greet someone.\n\n    With more text.\n    ", id="summary and text"
            ),
            pytest.param(
                "Returns:\n    On the first line it is the summary.",
                id="title as the summary",
            ),
            pytest.param(
                "Greet.\n\nArgs:\n\nNothing is indented here.",
                id="title without indented lines",
            ),
            pytest.param(
                "Greet.\n\nReturns: a greeting, in a sentence.",
                id="sentence that starts like a title",
            ),
            pytest.param(
                "Greet.\n\nThe returns\nare great.", id="title inside a sentence"
            ),
            pytest.param(
                "Greet.\n\n    Example:\n        greet()", id="section with an example"
            ),
        ],
    )
    def test_are_not_confused_with_other_text(self, text: str) -> None:
        """Without a section, not even whitespace changes."""
        assert trim_text(text, ["sections"]) == text


class TestDoctests:
    """Examples can go, together with everything that only introduces them."""

    @pytest.mark.parametrize(
        ("before", "after"),
        [
            pytest.param(
                "Add.\n\n>>> add(1, 2)\n3\n>>> add(1)\n1\n\nFast.\n",
                "Add.\n\nFast.",
                id="between text",
            ),
            pytest.param(
                "Add.\n\n    >>> add(\n    ...     1)\n    1\n\n    >>> x\n\n    Fast.",
                "Add.\n\n    Fast.",
                id="several blocks",
            ),
            pytest.param(
                "Add.\n\nExample:\n    >>> add(1)\n    1\n\nNote:\n    Fast.",
                "Add.\n\nNote:\n    Fast.",
                id="title without anything left",
            ),
            pytest.param(
                "Add.\n\nExamples\n--------\n>>> add(1)\n1\n\nNotes\n-----\nFast.",
                "Add.\n\nNotes\n-----\nFast.",
                id="NumPy title without anything left",
            ),
            pytest.param(
                "Add.\n\nExample:\n    Like this:\n\n    >>> add(1)\n",
                "Add.\n\nExample:\n    Like this:",
                id="title with text left",
            ),
            pytest.param(
                "Add.\n\n```python\n>>> add(1)\n1\n```\n\nFast.",
                "Add.\n\n\nFast.",
                id="in a fenced block",
            ),
            pytest.param(
                "Add.\n\n```python\n\n>>> add(1)\n1\n\n```\nFast.",
                "Add.\n\nFast.",
                id="in a fenced block with blank lines",
            ),
            pytest.param(
                "Add.\n\n```python\nadd(1)\n```\n\n>>> add(1)\n1\n\nFast.",
                "Add.\n\n```python\nadd(1)\n```\n\nFast.",
                id="next to a fenced block with something else",
            ),
            pytest.param(
                "Add.\n\n~~~python\n>>> add(1)\n1\n~~~\nFast.",
                "Add.\n\nFast.",
                id="in a block fenced with tildes",
            ),
            pytest.param(
                "Add.\n\n```\nadd(1)\n```\n```\nadd(2)\n```\n\n>>> add(1)\n1",
                "Add.\n\n```\nadd(1)\n```\n```\nadd(2)\n```",
                id="between fenced blocks that touch",
            ),
            pytest.param(
                "Add.\n\n>>> add(1)\n1\n\n```python",
                "Add.\n\n```python",
                id="before a fence that never closes",
            ),
            pytest.param(
                "Add.\n\n    Example:\n        >>> add(1)\n\n    Fast.",
                "Add.\n\n    Fast.",
                id="indented title",
            ),
            pytest.param(
                "Add.\n\n    Example:   \n    >>> add(1)\n\n    Fast.",
                "Add.\n\n    Fast.",
                id="title with spaces behind it",
            ),
            pytest.param(
                "Add.\n\nExamples\n--------\n>>> add(1)\n1\n\nFast.",
                "Add.\n\nExamples\n--------\n\nFast.",
                id="NumPy title with text left",
            ),
            pytest.param(
                "Add.\n\nUsage\n\n>>> add(1)\n1\n\nFast.",
                "Add.\n\nUsage\n\nFast.",
                id="a word that is not a title",
            ),
            pytest.param("Add.\n    >>> add(1)\n    1\n", "Add.", id="no blank line"),
            pytest.param("Add.\n\nx >>> 1\n", "Add.\n\nx >>> 1\n", id="shift operator"),
            pytest.param(
                "Add.\n\nExample:\n    add(1)\n",
                "Add.\n\nExample:\n    add(1)\n",
                id="example that is not a doctest",
            ),
        ],
    )
    def test_go_with_their_output_and_title(self, before: str, after: str) -> None:
        """What stays reads as if the example was never there."""
        assert trim_text(before, ["doctests"]) == after


class TestDetails:
    """Only the summary stays, which is what most editors show first."""

    @pytest.mark.parametrize(
        ("before", "after"),
        [
            pytest.param(
                "Add.\n\nMore.\n\nArgs:\n    a: One.\n", "Add.", id="one line stays"
            ),
            pytest.param(
                "\n    Add numbers\n    of any size.\n\n    More.\n    ",
                "\n    Add numbers\n    of any size.",
                id="paragraph of two lines stays",
            ),
            pytest.param("Add.\n    ", "Add.\n    ", id="nothing but a summary"),
            pytest.param("Add.", "Add.", id="nothing but one line"),
            pytest.param("", "", id="empty docstring"),
        ],
    )
    def test_go_after_the_first_paragraph(self, before: str, after: str) -> None:
        """The first paragraph stays whole, so no sentence is cut in half."""
        assert trim_text(before, ["details"]) == after


class TestCombinedParts:
    """Each part is removed on its own, so they can be combined."""

    def test_only_the_chosen_ones_go(self) -> None:
        """The text between them stays."""
        text = "Add.\n\nMore.\n\nArgs:\n    a: One.\n\n>>> add(1)\n1\n"
        assert trim_text(text, ["sections", "doctests"]) == "Add.\n\nMore."


class TestLiterals:
    """A docstring is cut in the source, where quotes and escapes matter."""

    @pytest.mark.parametrize("quotes", ['"""', "'''", 'r"""'])
    def test_keep_their_quotes(self, quotes: str) -> None:
        """A literal stays a literal of the same kind."""
        literal = f"{quotes}Do.\n\nArgs:\n    a: One.\n{quotes[-3:]}"
        assert trim_docstring(literal, ["sections"]) == f"{quotes}Do.{quotes[-3:]}"

    @pytest.mark.filterwarnings("error")
    def test_does_not_warn_about_escapes(self) -> None:
        """The warning would be about code that the user of slimify didn't write."""
        literal = '"""Match \\d.\n\nArgs:\n    a: One.\n"""'
        assert trim_docstring(literal, ["sections"]) == '"""Match \\d."""'

    @pytest.mark.parametrize(
        "literal",
        [
            pytest.param('"Do.\\n\\nArgs:\\n    a: One."', id="single quotes"),
            pytest.param('"""Do "it"\n\nArgs:\n    a: One.\n"""', id="ends in a quote"),
            pytest.param('"""Do.\\n\nArgs:\n    a.\\nb\n"""', id="escaped newlines"),
            pytest.param('"""Do."""\n"""\nArgs:\n    a: One.\n"""', id="two literals"),
        ],
    )
    def test_stay_whole_if_a_cut_could_change_the_text(self, literal: str) -> None:
        """If cutting the source could change the text that stays, it is not cut."""
        assert trim_docstring(literal, ["sections"]) == literal
