---
render_macros: true
---

# Chart the size of every release

`slimify history` downloads the releases of a package, and shows how large each wheel is, and how large it would be after slimming. With `-o` it also draws a chart, like the ones that show the stars of a repository on GitHub:

=== "Recording"

    {{ recording("history", "A terminal, where slimify history lists the size of three releases, before and after slimming") }}

=== "Text"

    ```console
    --8<-- "tests/usage/history.console"
    ```

It works for every package in the index, not only for your own. Nothing is installed, and no code of the package is run.

## On slimify itself

These are slimify's own releases, and what would be left of them without any comments and docstrings:

{{ run_on_itself("slimify history slimify --comments all --docstrings all -o size.svg") }}

## How to read it

- **Published** is the wheel as people download it. **Slimmed** is what slimify makes of it with your settings, so options such as `--comments all` lower that line.
- If you slim your releases already, the published wheels are the slimmed ones. Both lines are then the same, unless you ask for more than you did for the release.
- In the chart, releases are as far apart as the time between them. Some indexes have no dates. The releases are then spread evenly.
- The chart follows the light or dark mode of whoever looks at it. Open the image itself and point at a release to see its size.
- In old releases, slimify leaves modules alone that the Python you use can't read, such as those for Python 2. The wheel is then a little larger than it could be.

## Which releases count

- At most 30 releases, spread evenly from the first to the last. `--limit 100` measures more, and takes longer.
- Trial releases such as `1.1rc1` only count if there is nothing else. Releases that were yanked, or that have no wheel, never count.
- A fix for an older series is left out, such as 1.26.5 after 2.0. Otherwise the line would jump between the two.
- If a release has several wheels, it is the one for the system that you use, and for the newest version of Python. So the chart of a package with compiled code can differ between systems.

A wheel that can't be slimmed, for example because it is signed, is listed below the table with the reason.

## Keep the chart up to date

Make the chart when you publish your documentation, and write it to the folder that gets published:

```bash
slimify history greetings -o site/size.svg
```

Then show it in your README:

```markdown
![Size of every release](https://example.com/size.svg)
```

Run it after a release, because only then does the index have the new wheel. For a chart of your own, `--json` prints the exact sizes and dates.

To find out what made the wheel of one release larger, [compare it with the one before](growth.md).
