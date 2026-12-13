---
pr: pending
branch: Zeus-Delacruz/update-no-reboot-mid-install
---
The update service no longer reboots a box in the middle of a RAUC install. It asks RAUC whether an install is running before any reboot, and on its schedule it reboots only for an install it made itself; a slot written by CI, by hand or from USB waits for the owner's `onemind update apply`.
