Output site/assets/recordings/verify.gif
Set Height 600
Source docs/recordings/_look.tape
Source docs/recordings/_setup.tape

Type "slimify slim dist/*.whl -o slimmed --comments all --docstrings all"
Sleep 300ms
Enter
Wait+Screen /Written to/
Sleep 2s

Type "slimify verify dist/greetings-1.0-py3-none-any.whl slimmed/greetings-1.0-py3-none-any.whl"
Sleep 300ms
Enter
Wait+Screen /no differences/
Sleep 6s
