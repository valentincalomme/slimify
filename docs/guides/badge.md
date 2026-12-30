---
render_macros: true
---

# Make a badge

`slimify badge` prints a badge to paste in your README:

```console
--8<-- "tests/usage/badge.console"
```

With one wheel, slimify works out what it would save with your settings. If you have both wheels, pass them both: `slimify badge old.whl new.whl`. The percentage is rounded down.

## A badge that updates itself

The badge above is fixed text. [shields.io](https://shields.io/badges/endpoint-badge) can also read a badge from a JSON file at a public address:

```console
--8<-- "tests/usage/badge_json.console"
```

Write it to a file with `-o badge.json` in your build, publish that file, for example with your documentation, and use this image in your README:

```text
https://img.shields.io/endpoint?url=https://example.com/badge.json
```

Slimify's own README has such a badge. The [recipe that builds this documentation](https://github.com/valentincalomme/slimify/blob/main/justfile) also builds the wheel and writes `badge.json`.

## On slimify itself

This is the badge for slimify's own wheel, if it left out comments and docstrings:

{{ run_on_itself("slimify badge dist/*.whl --comments all --docstrings all") }}
