"""Tests for the chart of the sizes."""

import re
import xml.etree.ElementTree as ET
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from itertools import pairwise

import pytest

from slimify.chart import LABEL_WIDTH, LINE_HEIGHT, draw_history
from slimify.history import History, Release

SVG = "{http://www.w3.org/2000/svg}"
START = datetime(2026, 1, 1, tzinfo=UTC)
Point = tuple[str, int | None, int, int]


def draw(points: Sequence[Point], package: str = "demo") -> ET.Element:
    """Draw releases from their version, day, size and slimmed size."""
    releases = tuple(
        Release(
            version,
            None if day is None else START + timedelta(days=day),
            "x.whl",
            size,
            new_size,
        )
        for version, day, size, new_size in points
    )
    return ET.fromstring(
        draw_history(History(package, releases, len(releases), (), ()))
    )


def dots(image: ET.Element, kind: str) -> list[tuple[float, float]]:
    """Return where the releases are in one of the lines."""
    found = image.findall(f"{SVG}circle[@class='{kind}']")
    return [(float(dot.attrib["cx"]), float(dot.attrib["cy"])) for dot in found]


def texts(image: ET.Element) -> dict[str, tuple[float, float]]:
    """Return every text with its place."""
    return {
        f"{text.text}": (float(text.attrib["x"]), float(text.attrib["y"]))
        for text in image.iter(f"{SVG}text")
    }


class TestLines:
    """The place of each release says when it came and how large it is."""

    IMAGE = draw([("1.0", 0, 1000, 500), ("1.1", 10, 2000, 500), ("2.0", 40, 4000, 0)])

    def test_time_goes_to_the_right(self) -> None:
        """Ten of the forty days are a quarter of the way."""
        (start, _), (middle, _), (end, _) = dots(self.IMAGE, "published")
        assert (middle - start) / (end - start) == pytest.approx(0.25, abs=0.001)

    def test_size_goes_up_from_zero(self) -> None:
        """A scale that starts elsewhere makes a small change look large."""
        heights = [y for _, y in dots(self.IMAGE, "published")]
        bottom = dots(self.IMAGE, "slimmed")[-1][1]
        assert [bottom - y for y in heights] == pytest.approx(
            [(bottom - heights[-1]) * part for part in (0.25, 0.5, 1)], abs=0.2
        )
        assert texts(self.IMAGE)["0 B"][1] == pytest.approx(bottom + 4)

    def test_points_tell_their_size(self) -> None:
        """This shows when someone points at one."""
        titles = [title.text for title in self.IMAGE.iter(f"{SVG}title")]
        assert "1.1, published: 2.0 kB" in titles
        assert "1.1, slimmed: 500 B" in titles

    def test_without_dates_they_are_spread_evenly(self) -> None:
        """One unknown date is enough, because its place would be a guess."""
        points = [("1.0", 0, 9, 9), ("1.1", 1, 9, 9), ("1.2", None, 9, 9)]
        one, two, three = (x for x, _ in dots(draw(points), "slimmed"))
        assert two - one == pytest.approx(three - two)

    def test_one_release_is_in_the_middle(self) -> None:
        """There is no time between the first and the last then."""
        image = draw([("1.0", 0, 9, 5)])
        assert dots(image, "published")[0][0] == 392
        assert "2026-01-01" in texts(image)


class TestLabels:
    """They can all be read."""

    def test_name_releases_without_overlap(self, subtests: pytest.Subtests) -> None:
        """The ends and the first release of a series come before the others."""
        points = [(f"1.{n}", n, 9, 9) for n in range(50)]
        points += [(f"2.{n}", 50 + n, 9, 9) for n in range(50)]
        found = texts(draw(points))
        shown = {name: x for name, (x, _) in found.items() if re.match(r"\d\.", name)}
        with subtests.test("most important ones"):
            assert {"1.0", "2.0", "2.49"} <= shown.keys()
        places = sorted(shown.values())
        gaps = [b - a for a, b in pairwise(places)]
        with subtests.test("room for each"):
            assert min(gaps) >= LABEL_WIDTH - 0.1
        with subtests.test("no large holes"):
            assert max(gaps) < 2 * LABEL_WIDTH

    @pytest.mark.parametrize("size", [3, 99, 1234, 84_000, 310_700, 17_700_000])
    def test_sizes_are_round_numbers(self, size: int) -> None:
        """A few are enough, and the largest has to fit below the last one."""
        image = draw([("1.0", 0, size, size)])
        marks = [text for text, (x, _) in texts(image).items() if x == 62]
        assert 2 <= len(marks) <= 6, marks
        assert all(re.fullmatch(r"\d+(\.5)? k?M?B", mark) for mark in marks), marks
        assert dots(image, "published")[0][1] >= 92

    def test_last_sizes_stay_apart(self, subtests: pytest.Subtests) -> None:
        """They are next to each other if slimming saves little."""
        with subtests.test("close"):
            found = texts(draw([("1.0", 0, 1000, 990)]))
            assert found["990 B"][1] - found["1.0 kB"][1] == LINE_HEIGHT
        with subtests.test("the same"):
            image = draw([("1.0", 0, 990, 990)])
            assert [t.text for t in image.iter(f"{SVG}text")].count("990 B") == 1
        with subtests.test("far"):
            image = draw([("1.0", 0, 1000, 490)])
            _, height = dots(image, "slimmed")[0]
            assert texts(image)["490 B"][1] == pytest.approx(height + 4)

    def test_special_characters_are_only_text(self) -> None:
        """The names come from an index, and the image can be on a web page."""
        image = draw([("<b>", 0, 9, 9)], "a&b")
        assert {"<b>", "Wheel size of a&b"} <= texts(image).keys()


def test_colours_fit_light_and_dark() -> None:
    """An image in a README can't see which one the page has."""
    image = draw([("1.0", 0, 9, 9)])
    style = image.findtext(f"{SVG}style") or ""
    assert "prefers-color-scheme: dark" in style
