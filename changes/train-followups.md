---
pr: pending
branch: train/followups
---
The follow-ups train. Two harness fixes ride with the merged parts: the signed-UKI boot harnesses read `efibootmgr -v` again (up to three reads, two seconds apart) when a serial escape fragment hides the BootOrder line while the boot entries parsed, so a torn read is no longer judged; the criterion that slot A (or B) must lead BootOrder is unchanged (F-33). A new unit test reads the smoke harnesses' source and fails when a case they record is missing from the smoke legs' list, so an unlisted case is caught in the unit job instead of after a two-hour smoke run; F36 is exempt because it runs only in the separate desktop first-boot run.
