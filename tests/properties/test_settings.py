"""Rules for reading settings."""

import json
import tomllib
from pathlib import Path

from hypothesis import assume, example, given
from hypothesis import strategies as st

from slimify._config import format_settings, hide_address
from slimify._log import redact
from slimify.settings import Override, Settings, load_settings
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


TEXTS = st.lists(st.text(st.characters(exclude_categories=["Cs"]))).map(tuple)
COMMENTS = st.lists(st.text(st.characters(exclude_categories=["Cs"])).map("#{}".format))


class TestShowingSettings:
    """`slimify config` shows the settings in use, to use again or send to others."""

    @same_directory
    @given(
        keep=TEXTS,
        comments=COMMENTS.map(tuple),
        size=st.none() | st.integers(0),
        files=TEXTS.filter(bool),
    )
    @example(keep=(), comments=(), size=None, files=("0:0@",))
    def test_shown_settings_can_be_used_again(
        self,
        tmp_path: Path,
        keep: tuple[str, ...],
        comments: tuple[str, ...],
        size: int | None,
        files: tuple[str, ...],
    ) -> None:
        """Whatever is in them, `slimify config` makes a file with the same settings."""
        override = Override(files=files, comments=comments)
        original = Settings(comments, keep=keep, max_size=size, overrides=(override,))
        # What looks like a password is hidden in every setting, because people share
        # the output. Those settings are not the same afterwards.
        assume(all(redact(text) == text for text in (*keep, *comments, *files)))
        path = tmp_path / "slimify.toml"
        path.write_text(format_settings(original), encoding="utf-8")
        assert load_settings(config=path, environ={}) == original, (
            "the output gives other settings"
        )

    @given(st.text())
    @example("a/b")
    @example("[")
    @example("a@b/c@d")
    def test_a_password_never_shows(self, password: str) -> None:
        """Also when someone forgot to encode it, which makes the address ambiguous."""
        address = f"https://ann:{password}@example.org/simple"
        assert hide_address(address) in {
            "https://example.org/****",
            "https://****/****",
        }
