---
render_macros: true
---

{# The inputs and their descriptions come from action.yml, so change them there. #}

# Use the GitHub Action

One step makes the wheels that you built smaller and checks them. The summary of the run shows how much smaller they are, and what they are made of.

```yaml
- run: uv build
- uses: valentincalomme/slimify@v0.3.0rc0
  with:
    output: dist
    verify: true
```

Build them in any way you like. The action takes the wheels in `dist`, and here it also puts the smaller ones there, in place of the originals. A source distribution next to them stays as it is. With another directory, you keep both.

If something is wrong, the step fails and `output` gets nothing. Then a later step can't publish a wheel that is broken or too large.

## Only check

Without `output`, no wheel changes. The step fails when a wheel holds unnecessary files, or is over [the limit in your settings](limits.md):

```yaml
- run: uv build
- uses: valentincalomme/slimify@v0.3.0rc0
```

## Inputs

All of them are optional.

| Input | Default | Meaning |
| --- | --- | --- |
{% for name, input in action_inputs.items() -%}
| `{{ name }}` | {{ "`" ~ input.default ~ "`" if input.default else "" }} | {{ input.description }} |
{% endfor %}

An input wins over [the settings of your project](../reference/configuration.md), which the action reads too. So what your computer and GitHub should have in common, such as the comments to remove, is best kept there. The log of the step starts with [every setting that it uses](../reference/configuration.md#see-which-settings-are-used), and where each comes from. For a setting without an input, set its variable under `env`, such as `SLIMIFY_KEEP`.

## Verify

With `verify`, the action imports every module of both wheels, as [`slimify slim --verify`](verify.md#while-you-slim) does. This runs the code of your package.

If you build a wheel for each system, use the action in the job that built it. A wheel for another system, or for another version of Python than `python-version`, can't be imported there, so the step fails.

## Use the version in your lock file

The version behind the `@` is the one of the action, and it normally runs the slimify that comes with it. If slimify is one of the development dependencies of your project, let the action run that one instead:

```yaml
- run: uv build
- uses: valentincalomme/slimify@v0.3.0rc0
  with:
    slimify-command: uv run slimify
    output: dist
    verify: true
```

Your computer and GitHub then always use the same version, and only your lock file has to change for a new one. The command has to work in that job, so install uv and your project first. It is split at spaces, so a path in it can't have any. [A hook can use your lock file too](limits.md#use-the-version-in-your-lock-file).

## Pin it to a commit

A tag such as `v{{ version }}` can be moved to other code in most repositories, and that code then runs in your workflow. A commit never changes. So slimify's own workflows name the commit of every action, with the version in a comment. For slimify, that is:

```yaml
- run: uv build
- uses: valentincalomme/slimify@{{ commit }} # v{{ version }}
  with:
    output: dist
    verify: true
```

You don't have to look up commits yourself. [pinact](https://github.com/suzuki-shunsuke/pinact) replaces the version of every action in your workflows, and leaves it behind as a comment:

```bash
pinact run
```

[Dependabot](https://docs.github.com/en/code-security/dependabot/working-with-dependabot/keeping-your-actions-up-to-date-with-dependabot) then updates the commit and the comment together. [zizmor](https://docs.zizmor.sh) tells you when an action isn't pinned.

Tags of slimify's releases can't be moved, because GitHub locks them. A tool that checks your workflows can't see that, so it asks for the commit here too. [The hook](limits.md#pin-the-hook-to-a-commit) can be pinned in the same way.

## Next

- [Slim every release](../start/every-release.md) has complete workflows, up to publishing on PyPI.
- [Use a private index](private-index.md#in-github-actions) when your dependencies are not on PyPI.
