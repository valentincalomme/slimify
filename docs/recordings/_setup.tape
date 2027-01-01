# What the recordings in the guides have in common. Each of them starts with this.

Require slimify

Set Shell "bash"
Set FontFamily "JetBrains Mono"
Set FontSize 20
Set LetterSpacing 0
Set LineHeight 1.2
# 82 characters, which is enough for almost every line
Set Width 1040
Set Padding 28
Set Theme "Catppuccin Mocha"
Set Framerate 12
Set TypingSpeed 45ms
Set CursorBlink false
Set WaitTimeout 30s

# The files that the examples in tests/usage start from
Hide
Type "python -m tests.usage.shell"
Enter
Wait
Type "clear"
Enter
Wait
Show

Sleep 500ms
