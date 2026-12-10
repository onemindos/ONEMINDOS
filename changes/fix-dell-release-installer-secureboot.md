---
pr: 2040
branch: fix/dell-release-installer-secureboot
---
The release USB now boots with Secure Boot on when the firmware already trusts the OneMind signing key. The release pipeline tests that boot before publishing the installer. The installer reports when Secure Boot is already on.
