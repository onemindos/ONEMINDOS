---
pr: 2400
branch: Zeus-Delacruz/clamav-sync-retry
---
The on-box app scan can update its ClamAV signatures on hosts that have the clamav-freshclam package installed (#2399). On those hosts the package's AppArmor profile for /usr/bin/freshclam also applies to the scanner's freshclam. The profile allows writes only under /var/lib/clamav, so the update stopped with "Initialization error!" and every install that needed a scan was refused. This happened on every R530 CI runner. The update Job now also mounts the scan volume at /var/lib/clamav and writes there; clamscan reads the same folder. The refusal now carries freshclam's own error lines; before, only its last line was kept. A failed update is tried up to three times, with pauses of 20 and 60 seconds; a CDN cool-down or a run that hit its deadline is not retried. Download folders left by a killed run are cleared first. Nothing unscanned runs: an update that still fails refuses the approval, as before.
