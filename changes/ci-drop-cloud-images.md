---
pr: pending
branch: ci/drop-cloud-images
---
CI and releases: two tiers of boards (founder, 2026-12-08: no cloud images, foundation images only). Tier 1, x86_64-efi and its installer stick, is all that a pull request builds and tests and all that a release builds, gates on and publishes. Every other board (arm64-efi, vm, vm-do, the cloud images, rpi5, jetson-orin, the GPU and realtime variants) is tier 2: never part of a pull request or a release, built once a week and on demand by the new boards-weekly workflow, which opens a tracking issue when a board stops building. The board folders, os/cloud and the make targets stay.
