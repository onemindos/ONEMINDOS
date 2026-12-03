---
pr: pending
branch: codex/i13-spoken-alerts
---
Adds offline spoken alerts for boxes with their own screen. The new onemind say command (and internal/say) turns a short text into speech with Debian espeak-ng and plays it through PipeWire, with no network. The text is passed as one argument, never through a shell, control characters are dropped and it is cut at 300 characters. The owner switches spoken alerts on or off (off by default) and sets the volume with onemind say on, off and volume. espeak-ng (27.8 MB with its voice data) is added to the screen board package list only.
