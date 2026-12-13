---
pr: pending
branch: Zeus-Delacruz/ci-build-fixtures-once
---
The image workflow now builds the rootfs, the signed-UKI-route fixtures, the GRUB-route fixtures and the Secure Boot test image once per run. Until now each leg built its own copy: about 20 heavy builds a run, 18 of them repeats, which took 50 to 75 minutes each on the R530. Each build job runs the leg's former command once and publishes the result as a one-day artifact with its SHA-256. Every leg checks that SHA-256 and the set's own SHA256SUMS before it boots anything, then runs the same tests with the same timeouts and gates. Nightly and security-nightly runs are unchanged. The rule is pre-registered in test/qemu/CRITERIA.md section 11.
