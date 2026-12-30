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
Set Height 900
Set Padding 28
Set Theme "Catppuccin Mocha"
Set Framerate 12
Set TypingSpeed 45ms
Set CursorBlink false
Set WaitTimeout 5s

# Make the wheel of the examples, in an empty directory
Hide
Type `demo=$(mktemp -d) && python -c "import sys, pathlib, tests.demo as d; d.build_wheel(pathlib.Path(sys.argv[1]))" $demo/dist && cd $demo && clear`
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
