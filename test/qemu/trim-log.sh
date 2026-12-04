#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Trim a raw serial log to the lines that carry evidence and mask VM-internal addresses
# (QEMU user-net 10.0.2.x / fec0:: and any RFC1918) as <vm-private-ip> (brief 30 rule 9).
# Port of evidence/lab/rauc-1152/scripts/trim-logs.sh.   trim-log.sh <serial.log> > trimmed.log
# trim-log.sh --tail N <serial.log>: the last N lines unfiltered (same masking), for a boot that hung
# before any evidence line was printed (the AWS cloud-boot flake, leap run Day 1).
# The first-boot owner token is printed once on the console and must never reach an artifact.
mask() {
  sed -E -e 's/(OWNER TOKEN: )[0-9A-Za-z_-]{16,}/\1<owner-token>/g' \
         -e 's/10\.0\.2\.[0-9]+/<vm-private-ip>/g' -e 's/fec0:[0-9a-f:]+/<vm-private-ip>/g' \
         -e 's/(192\.168|172\.(1[6-9]|2[0-9]|3[01]))\.[0-9]+\.[0-9]+/<vm-private-ip>/g' \
         -e 's/10\.4[23]\.[0-9]+\.[0-9]+/<pod-ip>/g' \
         -e 's/(^|[^0-9.])10\.[0-9]+\.[0-9]+\.[0-9]+/\1<vm-private-ip>/g' \
  | cut -c1-260
}
# trim-log.sh --diag <serial.log>: the test-only early-boot evidence block (cloudboot.py DIAG_SH), masked,
# when a boot did not reach its first-boot line (issue 391). Prints nothing when the block is absent.
if [ "$1" = --diag ]; then
  tr -d '\r' < "$2" | sed -n '/ONEMIND-TEST-DIAG BEGIN/,/ONEMIND-TEST-DIAG END/p' | mask
  exit
fi
if [ "$1" = --tail ]; then
  case "$2" in ''|*[!0-9]*) echo "usage: trim-log.sh --tail N <serial.log>" >&2; exit 2;; esac
  tail -n "$2" "$3" | tr -d '\r' | mask
  exit
fi
grep -a -E '#####|GRUB-RAUC|HEALTH-GATE|BAD-BOOT|BAD-HANG|Kernel panic|watchdog|pre-install: trial|Marking target|Copying image|writing data|LastError|signature|not allowed|rauc v?1\.15|bundle-formats|--- state|ONEMIND_VERSION|^ORDER=|^[AB]_(OK|TRY)=|Booted from|boot status|pending|status: |cloud-init|FAILED|A start job is running|Timed out|DEPEND|emergency mode|Triggering OnFailure|ONEMIND-RECOVERY|ONEMIND-DATA|EFI stub: UEFI Secure Boot|RESCUE-(SLOT|DATA|FW|CHECK|REINSTALL|BUNDLE)|^F15LOGIN |^F15GOT |Secure boot (enabled|disabled)|^EFIVAR |DATA DISK|DATA-FAILURES|^(apps|kube-system|onemind-system) ' "$1" \
 | grep -a -v -E 'echo __R|grep -E' \
 | mask
