---
pr: 1845
branch: fix/basemap-fetch-retry
---
Image builds no longer fail when the connection to the world-map tile server drops: the built-in map download is tried up to five times, and its checksum is still what decides that the file is right. A reset connection had failed three image builds in two days, one of them during the first signed release.

The first real release run also failed in every image build at its upload step: with the real keys, the public keyring written next to the outputs was readable by root only, and the upload runs as the runner's user. The release script now writes that public certificate world-readable.

The same applies to the release stick: the installer job compares the image's Secure Boot db certificate with the committed one as the runner's user, and `release-image.sh` had copied it root-only from the 0700 key folder, so a release-mode stick would have failed there. That copy, and the bundle's own db certificate on a one-go release, are now world-readable too (`test/unit/test_release_outputs_readable.py` checks every copy from a key folder into an output folder).

The installer stick now fits on a GitHub release: its compressed image was 2.04 GiB, over GitHub's 2 GiB limit per file, so the nightly could not attach it to the release. The image inside the stick is now compressed harder (zstd -12 with a 128 MiB window, about 1.83 GiB, which the installer unpacks exactly as before). Every bundle and the stick are also checked against that limit in the job that makes them, so a file that grows too big fails there with a clear message instead of after the release tag is pushed (`scripts/release/asset-size.sh`: fails at 2 GiB, warns above 1.9 GiB).
