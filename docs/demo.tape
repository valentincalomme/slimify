# The recording at the top of the README and the documentation.
# VHS runs this and writes site/assets/demo.gif. That happens when the documentation is
# published, and `just record` does it on your computer. Git ignores the result.
# A test compares the commands with the examples in tests/usage.

Output site/assets/demo.gif

Require slimify

Set Shell "bash"
Set FontFamily "JetBrains Mono"
Set FontSize 20
Set LetterSpacing 0
Set LineHeight 1.2
Set Width 840
Set Height 960
Set Padding 28
# The colours of code in the dark mode of the site, see docs/assets/extra.css
Set Theme {"name": "slimify", "background": "#0a2436", "foreground": "#d5dfe6", "cursor": "#fdeedd", "selection": "#1f3a4f", "black": "#1f3a4f", "red": "#ff7b72", "green": "#a8d93a", "yellow": "#fde388", "blue": "#7cc0ea", "magenta": "#f0994f", "cyan": "#7fd6d0", "white": "#d5dfe6", "brightBlack": "#8fa3b2", "brightRed": "#ff7b72", "brightGreen": "#a8d93a", "brightYellow": "#fde388", "brightBlue": "#7cc0ea", "brightMagenta": "#f0994f", "brightCyan": "#7fd6d0", "brightWhite": "#ffffff"}
Set Framerate 12
Set TypingSpeed 45ms
Set CursorBlink false
Set WaitTimeout 5s

# Make the wheel of the examples, in an empty directory, and give the prompt our green
Hide
Type `demo=$(mktemp -d) && python -c "import sys, pathlib, tests.demo as d; d.build_wheel(pathlib.Path(sys.argv[1]))" $demo/dist && cd $demo && PS1='\[\e[32m\]> \[\e[0m\]' && clear`
Enter
Wait
Show

Sleep 500ms
Type "slimify inspect dist/greetings-1.0-py3-none-any.whl"
Sleep 300ms
Enter
Wait+Screen /smaller\./
Sleep 6s

Hide
Type "clear"
Enter
Wait
Show

Type "slimify slim dist/*.whl -o slimmed"
Sleep 300ms
Enter
Wait+Screen /Written to/
Sleep 5s
