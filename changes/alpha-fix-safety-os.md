---
pr: pending
branch: alpha/fix-safety-os
---
The box's voice is on from first boot: the x86 image ships Debian's espeak-ng, but nothing set `ONEMIND_LEGACY_SPEECH_ENGINE`, so Legacy said it had no voice on every box. Every hub boot now adds `ONEMIND_LEGACY_SPEECH_ENGINE=espeak-ng` to gateway.env when `/usr/bin/espeak-ng` is there and the file does not set it yet (an owner's own value, even an empty one that turns the voice off, is never touched), and the gateway's AppArmor profile may now run espeak-ng (without that rule the setting alone would still fail). Two new pre-registered first-boot QEMU checks: F48 opens the dashboard Terminal's socket with the gateway's own user and AppArmor profile, runs `id` in the PAM login shell for admin and sees the session end (the open risk of PR #1756); F49 checks the voice is on and the gateway really returns spoken audio, or, on a board without espeak-ng, says honestly there is none.
