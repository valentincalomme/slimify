---
render_macros: true
---

{% set files = study.steps.files -%}
{% set first = study.by_savings[:3] -%}

# What popular packages could save

This study slims the {{ study.packages | length }} packages with the most downloads on PyPI, and works out how much traffic that would save. The wheels were measured on **{{ study.measured }}** with slimify {{ study.slimify }}. The page isn't updated by itself, so newer versions of these packages can differ.

## In short

- **Most wheels are already tidy.** Without unnecessary files, {{ files.helped }} of the {{ study.packages | length }} get at least 1% smaller.
- **It still adds up.** All of them together would save about {{ terabytes(files.saved) }} of downloads a month, or {{ percent(files.share) }} of the traffic of all {{ study.packages | length }}.
- **Three packages make most of the difference.** {{ first[0].name }}, {{ first[1].name }} and {{ first[2].name }} account for {{ percent((first | sum(attribute="saved.files")) / files.saved, 0) }} of that.
- **Comments and docstrings are in almost every wheel.** Without comments too, half of the packages get at least {{ percent(study.steps.comments.median, 0) }} smaller. Without docstrings as well, that is {{ percent(study.steps.docstrings.median, 0) }}.

The sizes are measured. The traffic is an [estimate](#what-is-measured-and-what-is-estimated).

## What each step saves

Each step also does what the steps above it do.

| What goes | Settings | Half of the packages get smaller by at least | Packages that get at least 1% smaller | Traffic saved a month | Share of the traffic |
| --- | --- | ---: | ---: | ---: | ---: |
{% for title, options, step in [
    ("Unnecessary files", "the default", files),
    ("Comments", "`--comments all`", study.steps.comments),
    ("Sections of docstrings", "`--comments all --docstrings sections`", study.steps.sections),
    ("All docstrings", "`--comments all --docstrings all`", study.steps.docstrings),
] -%}
| {{ title }} | {{ options }} | {{ percent(step.median) }} | {{ step.helped }} | {{ terabytes(step.saved) }} | {{ percent(step.share) }} |
{% endfor %}

The first step suits almost every package. The last one doesn't: people see docstrings in their editor, and some packages [break without them](diagnose.md). [Choose your settings](profiles.md) helps you to decide.

## Where the traffic goes

These ten packages would save the most by leaving out unnecessary files:

| Package | Wheel | Smaller by | Downloads a month | Traffic saved a month |
| --- | ---: | ---: | ---: | ---: |
{% for package in study.by_savings[:10] -%}
| {{ package.name }} {{ package.version }} | {{ format_size(package.size) }} | {{ percent(package.shares.files) }} | {{ "{:,.0f}".format(package.downloads / 1e6) }} million | {{ terabytes(package.saved.files) }} |
{% endfor %}

A large share of a small wheel saves little, and a small share of a large wheel can save a lot.

## What is measured, and what is estimated

**Measured** is the size of each wheel, before and after slimming. It is the newest wheel that pip chose for {{ study.environment }}. Wheels for other systems and versions of Python have other sizes.
{%- if study.without_wheel %} {{ study.without_wheel }} of the most popular packages have no wheel for it, and are left out.{% endif %}

Slimify also compresses the files that stay again, and that is part of the result. Of the traffic saved by leaving out files, {{ percent(study.recompressed, 0) }} comes from that. A wheel with nothing to remove is not compressed again.

Newer versions of slimify also remove [code that can't run](slimming.md#code-that-goes-by-itself) from some wheels by default. That is not part of this study.

**Estimated** is the traffic: the downloads of a month times the size of that one wheel. Read it as an order of magnitude, for these reasons:

- People also download older versions, wheels for other systems, and source distributions. All of them count as a download of this wheel.
- Machines download too, such as CI and mirrors of PyPI. That is traffic, but it says little about how many people use a package.
- Downloads from a cache or a private mirror don't reach PyPI, so nobody can count them.

**Not tested** is whether each package still works. Slimify leaves files alone that the package refers to, but it can't know who else uses them. For example, other packages import `pandas.tests.extension`. Before you slim your own package, [compare the wheels](verify.md).

The download counts are those of [Top PyPI Packages](https://hugovk.dev/top-pypi-packages/), updated on {{ study.downloads_updated }}. They cover a full month.

## Repeat it

To check one package, download the same wheel and see what slimify makes of it. For the first in the table above:

```bash
pip download --no-deps --only-binary=:all: {{ first[0].name }}=={{ first[0].version }}
slimify slim --dry-run --code none {{ first[0].name | replace("-", "_") }}-*.whl
```

Add the settings from [the table](#what-each-step-saves) for the other steps. pip chooses the wheel that fits your system, so the size can differ from ours.

[The script behind this page](https://github.com/valentincalomme/slimify/blob/main/docs/study.py) measures all of them again, with `just study` in a checkout of the repository. The sizes in bytes are in [study.json](https://github.com/valentincalomme/slimify/blob/main/docs/study.json).

## All packages

The percentages say how much smaller the wheel gets with each step. The packages with the most downloads come first.

| Package | Wheel | Files | Comments too | Docstring sections too | All docstrings too |
| --- | ---: | ---: | ---: | ---: | ---: |
{% for package in study.packages -%}
| {{ package.name }} {{ package.version }} | {{ format_size(package.size) }} |
{%- for share in package.shares.values() %} {{ percent(share) }} |{% endfor %}
{% endfor %}
