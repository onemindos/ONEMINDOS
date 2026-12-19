---
pr: 2396
branch: Zeus-Delacruz/ci-build-fixtures-once
---
Image CI builds the Debian x86 rootfs, UKI and GRUB fixture sets, and Secure Boot test image once per run. Full dispatches also share the arm64 rootfs across image and battery. Each consumer downloads the producer’s immutable artifact ID within the current run and verifies the expected payload, checksum and fixture recipe before use. Standalone battery workflows keep their own builds. Suite commands, timeouts and completeness gates are unchanged. See test/qemu/CRITERIA.md section 11.
