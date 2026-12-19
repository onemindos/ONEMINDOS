---
pr: pending
branch: Zeus-Delacruz/ubuntu-hedge-wireguard-tools
---
The Ubuntu 26.04 hedge image installs wireguard-tools, as the Debian image has since the relay link (#1521). The rootfs build checks for the wg command on every leg, so the nightly ubuntu-hedge battery stopped at rootfs step 44 of 46 with "missing wg (wireguard-tools)" every night from 2 December. A unit test now keeps the package in the Ubuntu list.
