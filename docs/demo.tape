# The recording at the top of the README and the documentation.
# VHS runs this and writes site/assets/demo.gif. That happens when the documentation is
# published, and `just record` does it on your computer. Git ignores the result.
# A test compares the commands with the examples in tests/usage.

Output site/assets/demo.gif
Source docs/recordings/_look.tape
Set Width 840
Set Height 960
Source docs/recordings/_setup.tape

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
