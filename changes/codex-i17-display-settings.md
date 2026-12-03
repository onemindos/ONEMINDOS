---
pr: pending
branch: codex/i17-display-settings
---
The box's own screen now blanks, wakes and remembers monitors: the Debian screen tools (kanshi, wlr-randr, swayidle, wlopm, brightnessctl, wl-clipboard, grim) are on the x86 screen image without Recommends, the owner sets blank time, brightness and each monitor's mode and rotation in Settings, Appearance, Display (or with `onemind system display`), the gateway writes the swayidle and kanshi files on /data, and a small session service applies them within seconds. A mode is saved only if a connected monitor lists it. Real panel behaviour is not yet tried on the Dell.
