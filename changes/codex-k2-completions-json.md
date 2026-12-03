---
pr: 1470
branch: codex/k2-completions-json
---
Lane K2: shell completion now knows the box. Besides command and flag names, bash, zsh and fish complete saved context names after `--context` and app ids after `onemind apps info`, `install` and `remove` (install offers apps not yet installed, remove offers installed ones), asking the gateway with a 2 second limit and offering nothing, quietly, when no box or token is set. New `onemind commands [--json]` prints the whole command tree as data for scripts, the OneMind shell and `onemind selftest`.
