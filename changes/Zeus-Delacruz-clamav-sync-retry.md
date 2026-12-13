---
pr: 2400
branch: Zeus-Delacruz/clamav-sync-retry
---
The on-box app scan now says why a ClamAV signature update failed and tries it again (#2399). freshclam's own error and warning lines are kept in the refusal; before, only its last line was kept ("ERROR: Initialization error!"), which hid the cause. A failed update is tried up to three times, with pauses of 20 and 60 seconds. A CDN cool-down, or a run that hit its deadline, is not retried. Download folders left by a killed run are cleared first. Nothing unscanned runs: an update that still fails makes the scan unavailable and refuses the approval, as before.
