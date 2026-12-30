"""Rules for reading settings."""

import json
import tomllib
from pathlib import Path

from hypothesis import given
from hypothesis import strategies as st

from slimify.settings import (
    load_settings,
)
from tests.properties.helpers import same_directory

PATTERNS = st.text(
    st.characters(codec="utf-8", exclude_categories=["C", "Z"], exclude_characters=","),
    min_size=1,
)
OPTIONS = st.fixed_dictionaries(
    {},
    optional={
        "comments": st.lists(st.sampled_from(["all", "todos", "# region*"])),
        "docstrings": st.lists(st.sampled_from(["all", "private:sections"])),
        "keep": st.lists(PATTERNS, min_size=1),
        "remove": st.lists(PATTERNS, min_size=1),
        "max-size": st.integers(0, 10**12),
        "exclude-dependencies": st.lists(PATTERNS.filter(lambda n: n != "none")),
    },
)


class TestSettings:
    """There are three ways to write a setting, and no difference between them."""

    @same_directory
    @given(OPTIONS)
    def test_mean_the_same_everywhere(
        self, tmp_path: Path, options: dict[str, list[str] | int]
    ) -> None:
        """A file, the environment and options are three ways to write one thing."""
        text = "\n".join(
            f"{key} = {json.dumps(value, ensure_ascii=False)}"
            for key, value in options.items()
        )
        assert tomllib.loads(text) == options, "the test wrote the wrong file"
        (tmp_path / "slimify.toml").write_text(text, encoding="utf-8")
        from_file = load_settings(directory=tmp_path, environ={})
        environ = {
            f"SLIMIFY_{key.upper().replace('-', '_')}": (
                str(value) if isinstance(value, int) else ",".join(value)
            )
            for key, value in options.items()
        }
        nowhere = tmp_path / "nowhere"
        assert load_settings(directory=nowhere, environ=environ) == from_file, (
            "the environment gives other settings than the file"
        )
        assert load_settings(options, directory=nowhere, environ={}) == from_file, (
            "options give other settings than the file"
        )
