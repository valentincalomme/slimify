"""Draw how the size of a package changed."""

import math
from collections.abc import Iterator, Sequence
from html import escape
from itertools import chain

from slimify.history import History, Release
from slimify.settings import format_size

__all__ = ["draw_history"]

WIDTH, HEIGHT = 800, 420
LEFT, RIGHT, TOP, BOTTOM = 72, 712, 92, 352
# The space that a version and its date need below the chart
LABEL_WIDTH = 84
LINE_HEIGHT = 16
MOST_LINES = 5

# An image in a README can't know the colours of the page, so it brings its own, for
# light and dark. People with any kind of colour blindness can tell the lines apart.
STYLE = """\
text { font: 12px system-ui, -apple-system, "Segoe UI", sans-serif; fill: #666 }
.back { fill: #fff } .title { font-size: 18px; font-weight: 600 }
.title, .strong { fill: #191919 } .grid { stroke: #e6e6e6 }
.line { fill: none; stroke-width: 2; stroke-linejoin: round; stroke-linecap: round }
.area { fill: #257de0; opacity: .1 }
.published { stroke: #257de0 } .slimmed { stroke: #f47230 }
circle { stroke-width: 2 } circle.published { fill: #257de0; stroke: #fff }
circle.slimmed { fill: #f47230; stroke: #fff }
@media (prefers-color-scheme: dark) {
text { fill: #9c9c9c } .back { fill: #191919 } .title, .strong { fill: #efefef }
.grid { stroke: #333 } .published { stroke: #338ced } .slimmed { stroke: #e76624 }
circle.published { fill: #338ced; stroke: #191919 }
circle.slimmed { fill: #e76624; stroke: #191919 }
}"""


def draw_history(history: History) -> str:
    """Return a chart of the sizes of each release, as an SVG image.

    One line has the published wheels, and the other the slimmed ones. Releases are as
    far apart as the time between them, or evenly if the index has no dates.
    """
    releases = history.releases
    title = f"Wheel size of {history.package}"
    places = _find_places(releases)
    step = _find_step(max(max(r.size, r.new_size) for r in releases))
    top = step * math.ceil(max(max(r.size, r.new_size) for r in releases) / step)

    def height(size: float) -> float:
        return BOTTOM - (BOTTOM - TOP) * size / top

    size = f'width="{WIDTH}" height="{HEIGHT}"'
    box = f'viewBox="0 0 {WIDTH} {HEIGHT}"'
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" {size} {box} role="img">',
        f"<title>{escape(title)}</title>",
        f"<style>\n{STYLE}\n</style>",
        f'<rect class="back" {size} rx="8"/>',
        f'<text class="title" x="24" y="36">{escape(title)}</text>',
    ]
    for mark in range(0, top + 1, step):
        y = height(mark)
        lines += [
            f'<path class="grid" d="M{LEFT} {y:.1f}H{RIGHT}"/>',
            _text(LEFT - 10, y + 4, format_size(mark).replace(".0 ", " "), "end"),
        ]
    for n in _choose_labels(releases, places):
        released = releases[n].released
        lines += [
            f'<path class="grid" d="M{places[n]:.1f} {BOTTOM}v6"/>',
            _text(places[n], BOTTOM + 22, releases[n].version, "middle", "strong"),
        ]
        if released is not None:
            lines.append(_text(places[n], BOTTOM + 38, f"{released:%Y-%m-%d}"))
    sizes = {
        "published": [release.size for release in releases],
        "slimmed": [release.new_size for release in releases],
    }
    ends = _keep_apart(*(height(values[-1]) for values in sizes.values()))
    for kind, end, legend in zip(sizes, ends, (24, 124), strict=True):
        heights = [height(size) for size in sizes[kind]]
        points = zip(places, heights, strict=True)
        path = "L".join(f"{x:.1f} {y:.1f}" for x, y in points)
        if kind == "published":
            # The slimmed line covers the other one if there is nothing to remove. This
            # still shows then.
            area = f"M{places[0]:.1f} {BOTTOM}L{path}V{BOTTOM}Z"
            lines.append(f'<path class="area" d="{area}"/>')
        lines += [
            f'<path class="line {kind}" d="M{legend} 60h16"/>',
            _text(legend + 22, 64, kind.capitalize(), "start", "strong"),
            f'<path class="line {kind}" d="M{path}"/>',
        ]
        # Only who opens the image itself can point at these.
        for n, (x, y) in enumerate(zip(places, heights, strict=True)):
            name = f"{releases[n].version}, {kind}: {format_size(sizes[kind][n])}"
            lines.append(
                f'<circle class="{kind}" cx="{x:.1f}" cy="{y:.1f}" r="4">'
                f"<title>{escape(name)}</title></circle>"
            )
        if kind == "slimmed" or ends[0] != ends[1]:
            label = format_size(sizes[kind][-1])
            lines.append(_text(places[-1] + 12, end + 4, label, "start", "strong"))
    return "\n".join([*lines, "</svg>", ""])


def _text(x: float, y: float, text: str, anchor: str = "middle", kind: str = "") -> str:
    """Return a text that starts, ends or has its middle at this place."""
    name = f' class="{kind}"' if kind else ""
    place = f'x="{x:.1f}" y="{y:.1f}" text-anchor="{anchor}"'
    return f"<text{name} {place}>{escape(text)}</text>"


def _find_places(releases: Sequence[Release]) -> list[float]:
    """Return how far to the right each release is."""
    times = [r.released.timestamp() for r in releases if r.released is not None]
    if len(times) < len(releases):
        times = [float(n) for n in range(len(releases))]
    start, duration = times[0], times[-1] - times[0]
    if not duration:
        return [(LEFT + RIGHT) / 2 for _ in times]
    return [LEFT + 24 + (RIGHT - LEFT - 48) * (t - start) / duration for t in times]


def _find_step(largest: int) -> int:
    """Return the distance between the lines in the back, as a round number.

    >>> _find_step(310_000), _find_step(3)
    (100000, 1)
    """
    power = 10 ** max(0, math.floor(math.log10(largest)) - 1)
    steps = (factor * power for factor in (1, 2, 5, 10, 20, 50))
    return next(step for step in steps if largest <= step * MOST_LINES)


def _choose_labels(
    releases: Sequence[Release], places: Sequence[float]
) -> Iterator[int]:
    """Yield which releases get a label, so that none are on top of each other."""
    firsts = [
        n
        for n in range(1, len(releases))
        if releases[n].version.split(".")[0] != releases[n - 1].version.split(".")[0]
    ]
    # The ends say the most, and then the first release of each series.
    last = len(releases) - 1
    taken: list[float] = []
    for n in chain([last, 0], firsts, range(last)):
        if all(abs(places[n] - place) >= LABEL_WIDTH for place in taken):
            taken.append(places[n])
            yield n


def _keep_apart(one: float, other: float) -> tuple[float, float]:
    """Move two labels away from each other if they would overlap."""
    missing = LINE_HEIGHT - abs(other - one)
    # If they are at the same height, one label is enough.
    if missing <= 0 or one == other:
        return one, other
    return one - missing / 2, other + missing / 2
