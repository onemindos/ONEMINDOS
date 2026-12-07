---
pr: 1845
branch: fix/basemap-fetch-retry
---
Image builds no longer fail when the connection to the world-map tile server drops: the built-in map download is tried up to five times, and its checksum is still what decides that the file is right. A reset connection had failed three image builds in two days, one of them during the first signed release.

The first real release run also failed in every image build at its upload step: with the real keys, the public keyring written next to the outputs was readable by root only, and the upload runs as the runner's user. The release script now writes that public certificate world-readable.
