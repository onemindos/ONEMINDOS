---
pr: 2623
branch: Zeus-Delacruz/repro-verified-places
---
The check that two builds of the system give the same bytes no longer depends on what GeoNames serves that day. GeoNames replaced its list of places on Dec 30, 2026, and since then this check stopped at the pinned checksum before it could compare anything. It now takes the same kept and verified pair of files as the image build, checks both pins before each of its two builds, and stops with a clear text when the pair is missing. The pins and the comparison are unchanged. On a developer's machine `make repro-check` works as before, and says where to get the pair.
