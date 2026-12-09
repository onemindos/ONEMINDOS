# Moving from Debian 13 to Debian 14: what it costs, and the monthly "next version" test build

Founder question (Zeus, 2026-12-07): "We decided on Debian 13 and add all these things. If Debian 14 comes out mid-2027, would we have a painful migration?" Ties to D-007 (Debian 13 is the shipping base) and the Debian-native-first rule.

## Short answer
No, not for a box owner. The work is ours, in build and test.

## Why it is easy for the owner
- OneMind OS ships as a **whole image with two slots** (A/B, RAUC). A new base is a new image: we build it on Debian 14, run every boot test, and ship it as a normal signed update.
- The box writes it to the spare slot and reboots. If the health checks fail, **it boots the Debian 13 slot again by itself**.
- Files, apps and settings live on the separate data disk and are not rewritten by the update.
- A regular Debian user upgrades thousands of packages in place. Our boxes never do that.

## Why Debian-native makes it easier
| What we add now | At Debian 14 |
|---|---|
| Debian's own packages (firmware, gpsd, the package sets we turn into kits) | Come along automatically, in newer versions |
| Packages we rebuild because Debian 13 lacks them (for example a local AI engine) | Debian 14 has them natively, so we delete our copy |
| Things we build entirely on our own | These cost migration work, which is why "Debian first" matters |

## Where the real work is (ours)
- Re-running the whole QEMU battery on the new base and fixing what changed (kernel, drivers, config formats, systemd).
- k3s and database versions: a tested upgrade path for their data.
- Community tool packs (signed systemd-sysext layers) match one OS version. On a base change they switch off until rebuilt. That is the safe behaviour by design; we rebuild the official ones ahead of time and tell owners.

## No deadline pressure
Debian 13 has regular security support until 2028-08-09 and LTS until 2030-06-30 (source: research-output/debian-deep/01-DEBIAN-NATIVE-GAPS.md, from Debian's release information). Debian 14's date is not announced; mid-2027 is an estimate from Debian's roughly two-year rhythm. We can move 6 to 12 months after it lands, when our tests are green.

## The habit: a monthly test build on Debian's "next version" track
**Status: planned, not built yet** (founder asked to document it, 2026-12-07; to add after the first signed release).

- **What:** once a month, CI builds the image against Debian *testing* (the future Debian 14) instead of Debian 13 and runs the first-boot and battery tests on it.
- **It ships nowhere:** no release, no signing with real keys, no publish. It is a report only, and it never blocks a pull request or a train.
- **Why:** it shows early what will break (a renamed package, a changed default, a failing unit), one small surprise a month instead of all of them on migration day.
- **Output:** a short list per run: packages missing or renamed in testing, tests that fail, and things we rebuild ourselves that Debian now ships (so we can plan to drop them).
- **Cost:** one image build and battery a month on the existing CI machines.
- **How (sketch for the builder):** a scheduled workflow that sets the suite to `testing` for the rootfs build, tolerates failure, and files or updates one tracking issue with the differences. Keep it informational, like ci-apps.
