# How slimify is built

Slimify reads a finished wheel, decides what can go, and writes a new wheel. A wheel is a zip file, so it never needs to install or build a package for that. It is written in Python, and has no dependencies.

## The modules

Everything is in `src/slimify`. Modules without an underscore in front can be [used from Python](../reference/python.md). The others are only for slimify itself, and can change at any time.

| Module | What it does |
| --- | --- |
| `cli` | Runs the commands: calls the other modules, and prints their reports |
| `settings` | Combines options, environment variables and files into one `Settings` object |
| `inspection` | Opens a wheel, and finds the unnecessary files in it |
| `slimming` | Writes the smaller wheel |
| `comments` | Finds the comments that a wheel still holds, for `slimify check` |
| `makeup` | Measures what a wheel is made of |
| `comparison` | Finds what differs in size between two wheels |
| `history` | Measures the releases of a package, before and after slimming |
| `chart` | Draws those sizes as an image |
| `verification` | Imports every module of two wheels, or runs a command with each, and compares what happens |
| `diagnosis` | Searches for what a package can't do without |
| `dependencies` | Finds out what else gets downloaded, and how large that is |
| `badge` | Makes a badge from two sizes |
| `_rules` | Decides from a path alone whether a file looks unnecessary |
| `_compiled` | Finds what a compiled file only holds for debuggers |
| `_advice` | Suggests settings that leave the unnecessary files out of the build |
| `_compression` | Compresses files on several threads, and writes them to a zip file |
| `_references` | Finds what a module mentions, with `ast` |
| `_source` | Slims the source of a module, and removes its comments and docstrings |
| `_code` | Removes statements, branches and type hints from the source of a module |
| `_comments` | Chooses which comments go, and finds the licence notices that stay |
| `_layout` | Removes spaces and line breaks from the source of a module |
| `_module` | Reads the source of a module, and finds its comments |
| `_target` | Works out where a wheel can be installed, and which conditions that decides |
| `_trim` | Shortens the text of one docstring |
| `_progress` | Passes on how far a function is, if someone asked for that |
| `_terminal` | Adds colours to text or takes them out, and draws the line with the progress |
| `_index` | Finds the releases of a package in an index, and downloads their wheels |
| `_log` | Runs other programs, and hides passwords in what gets logged |
| `_options` | Describes the commands and options, with their texts for `--help` and the reference |
| `_as_text` | Turns reports into text and Markdown |
| `_as_json` | Turns reports into JSON, with every field they have |
| `_config` | Shows the settings in use as a settings file, for `slimify config` |
| `_skill` | Writes the instructions for coding agents to a project, for `slimify skill` |
| `_build` | Builds the wheel of a project like a release does, for `--build` |
| `_hatch` | Runs `slimify slim` during a build with Hatchling, which is the only one that loads this module |

`__main__` makes `python -m slimify` work, and `__init__` only holds the version. The instructions themselves are in `.agents/skills/slimify/SKILL.md`, next to the modules.

## Which module uses which

```d2
direction: down
_hatch -> cli
cli -> [_options; _as_json; comments; badge; _build; _config]
[_options; _as_json] -> _as_text
_options -> _skill
cli -> chart
_as_text -> [diagnosis; comparison; history; _terminal]
chart -> history
history -> [_index; slimming]
_index -> dependencies
comparison -> makeup
diagnosis -> [slimming; verification]
slimming -> _compression
[slimming; makeup; comments] -> inspection
[verification; dependencies] -> inspection
makeup -> _compiled
inspection -> [_source; _advice]
_source -> [_code; _layout; _trim]
_advice -> _rules
_code -> [_rules; _target; _module; _comments]
_layout -> _module
_config -> _code
_module -> _references
```

An arrow means "uses". To keep the picture readable, it leaves out `settings`, `_log` and `_progress`, which many modules use, and arrows that only skip a step. Arrows only go down: only `cli` decides what gets printed, and only `cli` and `_options` know about options.

## What happens during `slimify slim`

1. `cli` reads the options, and `load_settings` combines them with the environment and the first configuration file that exists.
2. `slim_wheel` opens the wheel as `WheelContents`. This works out where each file will be installed, and which files look unnecessary.
3. `WheelContents.report` follows the imports of the package, and takes the files that it does use off that list. See [How it finds unnecessary files](files.md).
4. If the settings or [the name of the wheel](code.md#details-about-code) ask for changes in code, `slim_source` shortens each module that stays, and removes comments from type stubs. It checks that the result is still the same program. See [How it changes code](code.md).
5. The new wheel is written to a temporary directory, with an updated `RECORD`. This is the list of files and hashes that installers use.
6. It moves to its place in one step. If there was nothing to remove, it is a copy of the original.
7. The function returns a `SlimReport`, and `cli` turns that into text or JSON.

A dry run does the same, and leaves out the move. That is why its numbers are exact.

## Rules that hold everywhere

**Functions return reports.** Each command has a function that returns a frozen dataclass, such as `Report` or `SlimReport`. `_as_text` and `_as_json` make everything that is printed from it. So the text, the JSON and the use from Python can't tell different stories.

**Unsure means unchanged.** `slim_source` raises `CannotSlimError` when it can't change a module safely. The module then stays as it was, and the report gives the reason. An unknown setting is an error, because ignoring it would hide a typing mistake.

**Everything can be followed.** Each module logs its steps with `logging`, always at the level `DEBUG`, and only `cli` decides whether to show them. Log a step when it explains a result, such as why a file stays. Start other programs with `run` from `_log`, which logs them. Give a text that can hold an address to `redact`, so that a password never gets into a log.

**Long work says how far it is.** Loop over the files of a wheel with `track` from `_progress`, and call `step` before something that can't be counted, such as running pip. Nothing happens with that unless `cli` listens, which it only does for someone at a terminal.

**Colour never carries the message.** `_as_text` uses the functions in `_terminal`, such as `bold` and `green`, and `show` takes the colours out again when they can't be shown. So the text has to say the same without them. Only the bars next to the sizes are gone then.

**The same input gives the same wheel.** Order, dates and permissions are copied from the original, and nothing is random. Only the compression differs a little between versions of Python.

**Threads only compress.** `_compression` works on several files at once, because `zlib` lets other threads run meanwhile. Everything else happens one after another. The files are written in the order of the original, whichever is ready first, so the number of processors has no influence on the wheel.

**A failure leaves nothing behind.** The original is replaced in one step or not at all.

**Reading never runs the package.** `inspect`, `slim`, `check`, `history` and `badge` only parse code. `verify`, `diagnose` and `slim --verify` do run it, and their pages say so. `--build` runs the build of your own project.

**Paths in a wheel always use slashes.** They are a `PurePosixPath` or text, also on Windows. Only files on the disk are a `Path`.

## Broken and unusual wheels

`open_wheel` turns every way in which a zip file can be damaged into one `InvalidWheelError`. Open wheels with it in each new command, so that users get a short message instead of a traceback.

Files under `.dist-info` are never flagged, because installers need them. In a `.data` directory, only `purelib` and `platlib` are looked at, because scripts, headers and data are there on purpose.
