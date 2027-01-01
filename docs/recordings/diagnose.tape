Output site/assets/recordings/diagnose.gif
# A terminal also shows each thing that is needed as soon as it is found, on a line of its own
Set Height 600
Source docs/recordings/_look.tape
Source docs/recordings/_setup.tape

Type "slimify diagnose shell/*.whl --comments all --docstrings all -o slimmed"
Sleep 300ms
Enter
Wait+Screen /Written to/
Sleep 6s
