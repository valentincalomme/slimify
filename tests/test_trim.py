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


@pytest.mark.parametrize("style", SECTIONS)
def test_removes_api_sections(style: str) -> None:
    """The description stays, and each style of section goes."""
    text = f"Greet someone.\n\n        In a friendly way.\n{SECTIONS[style]}"
    assert (
        trim_text(text, ["sections"]) == "Greet someone.\n\n        In a friendly way."
    )


@pytest.mark.parametrize("style", ["google", "sphinx"])
def test_keeps_text_after_sections(style: str) -> None:
    """Trimming goes on where the section ends, not at the end of the docstring."""
    example = "        Example:\n            greet('Ada')"
    text = f"Greet someone.\n{SECTIONS[style].rstrip()}\n\n{example}\n"
    assert trim_text(text, ["sections"]) == f"Greet someone.\n\n{example}"


def test_keeps_other_numpy_sections() -> None:
    """Notes and examples help in an editor."""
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
    "text",
    [
        "Greet someone.",
        "Greet someone.\n\n    With more text.\n    ",
        "Returns:\n    On the first line it is the summary.",
        "Greet.\n\nArgs:\n\nNothing is indented here.",
        "Greet.\n\nReturns: a greeting, in a sentence.",
        "Greet.\n\nThe returns\nare great.",
        "Greet.\n\n    Example:\n        greet()",
    ],
)
def test_leaves_other_text_alone(text: str) -> None:
    """Without a section, not even whitespace changes."""
    assert trim_text(text, ["sections"]) == text


def test_numpy_sections_that_touch() -> None:
    """An empty section ends where the next one starts, also at the end."""
    text = "Add.\n\nReturns\n-------\nNotes\n-----\nFast."
    assert trim_text(text, ["sections"]) == "Add.\n\nNotes\n-----\nFast."
    assert trim_text("Add.\n\nReturns\n-------", ["sections"]) == "Add."


def test_google_section_of_one_line() -> None:
    """What comes right after it stays."""
    text = "Add.\n\nReturns:\n    One.\nFast.\n:returns: One.\nReally."
    assert trim_text(text, ["sections"]) == "Add.\n\nFast.\nReally."


@pytest.mark.parametrize("quotes", ['"""', "'''", 'r"""'])
def test_keeps_the_quotes(quotes: str) -> None:
    """A literal stays a literal of the same kind."""
    literal = f"{quotes}Do.\n\nArgs:\n    a: One.\n{quotes[-3:]}"
    assert trim_docstring(literal, ["sections"]) == f"{quotes}Do.{quotes[-3:]}"


@pytest.mark.filterwarnings("error")
def test_does_not_warn_about_escapes() -> None:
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
def test_leaves_difficult_literals_alone(literal: str) -> None:
    """If cutting the source could change the text that stays, it is not cut."""
    assert trim_docstring(literal, ["sections"]) == literal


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
def test_removes_doctests(before: str, after: str) -> None:
    """Examples go with their output, and with a title that is left empty."""
    assert trim_text(before, ["doctests"]) == after


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("Add.\n\nMore.\n\nArgs:\n    a: One.\n", "Add."),
        (
            "\n    Add numbers\n    of any size.\n\n    More.\n    ",
            "\n    Add numbers\n    of any size.",
        ),
        ("Add.\n    ", "Add.\n    "),
        ("Add.", "Add."),
        ("", ""),
    ],
)
def test_removes_details(before: str, after: str) -> None:
    """The first paragraph stays whole, so no sentence is cut in half."""
    assert trim_text(before, ["details"]) == after


def test_parts_can_be_combined() -> None:
    """Text and other examples stay."""
    text = "Add.\n\nMore.\n\nArgs:\n    a: One.\n\n>>> add(1)\n1\n"
    assert trim_text(text, ["sections", "doctests"]) == "Add.\n\nMore."
