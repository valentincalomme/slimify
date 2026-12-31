# Security

## Report a vulnerability

Please don't open an issue for it, because everyone can read those. [Report it privately](https://github.com/valentincalomme/slimify/security/advisories/new) instead. You need a GitHub account, and only you and the maintainers can see what you send.

Describe what someone could do with it, and how to repeat it: the command, the version of slimify, and a small wheel if one is needed. Leave out passwords and code that isn't yours to share.

We answer in the private report, and work out a fix with you there. Once a version with the fix is on PyPI, we publish what was wrong, and name you if you want that.

## Which versions get fixes

Only the newest one on PyPI, which can be a trial version such as `0.1.0rc1`. Fixes come in a new version.

## What counts

Slimify opens wheels that other people made, so a wheel should not be able to do harm. For example, these are vulnerabilities:

- a wheel that makes slimify write outside the directories it should write to
- a wheel whose code runs when slimify only reads or slims it
- a password for a package index that shows up in the log or an error message

These are not:

- `slimify verify` and `slimify diagnose` run the code of a package, because they import it. Only use them on packages that you trust.
- `--build` runs your build tool, and with it the code that builds your package.
- Slimify removes too much, or leaves something in. That is a [bug](https://github.com/valentincalomme/slimify/issues/new/choose), unless it puts someone at risk.
