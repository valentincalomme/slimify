---
render_macros: true
---

# Work with coding agents

An agent such as Claude Code, Codex or Cursor can slim your wheels and set limits, but it may not know slimify. The `skill` command writes instructions that tell it which steps to take, which settings there are, and when to ask you first:

{{ run_on_itself("slimify skill") }}

Both files are the same [Agent Skill](https://agentskills.io). Several agents share the first directory, and Claude Code reads the second. Run the command in the main directory of your repository, and commit the files.

They describe the version of slimify that you have, so run the command again after an update. It only replaces files that it wrote itself. If one of them is your own, or a link, nothing is written.

If slimify is in your lock file, let CI tell you when that is needed. This exits with 1 if a file is missing or comes from another version, and changes nothing:

```bash
slimify skill --check
```

## What the agent is told

- To look for your settings first, and to try things with `--dry-run`
- To let the build leave out unnecessary files where that is possible
- What each command does, and what its exit code means
- To ask before it removes docstrings or parts of the code, raises a limit, or replaces a wheel

This is the whole text. The tests run its commands and load its settings:

````markdown title="SKILL.md"
--8<-- "src/slimify/.agents/skills/slimify/SKILL.md"
````

## Other ways to find it

- `slimify --help` ends with the address of this site and the place of the instructions on your computer. An agent finds them there in a project without the files.
- If slimify is a dependency of your project, [Library Skills](https://library-skills.io) finds them in the package. `uvx library-skills` makes links to the skills of all your packages at once.

## Don't rely on it alone

An agent can overlook instructions. [The hook](limits.md#before-you-push) and [the GitHub Action](action.md) check every wheel, so use one of those too.

If your own package ships a skill, slimify [leaves it alone](slimming.md#instructions-for-coding-agents).
