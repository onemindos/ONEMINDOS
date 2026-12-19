---
pr: pending
branch: Zeus-Delacruz/image-hosted
---
The OS image builds and boot tests (image.yml and the battery) now run on GitHub-hosted runners for every run, pushes to main, the nightly and train builds included. The R530 runs them only when the new repo variable R530_IMAGE is on, so the same jobs and checks can still run on our own hardware. The R530's limits on how many test legs run at once now apply only on the R530, so hosted runs start every battery, Secure Boot and smoke leg together. Each heavy job also records its lowest free disk space in the job summary, so the disk headroom comes from real runs. No test was changed or dropped. Part of epic #2454.
