# QEMU battery, x86 site real-time kernel (B11)

**Status:** PRE-REGISTERED. Written 2026-12-01 before building the site board or implementing this check. The file's SHA-256 is in `PREREGISTRATION.sha256`. Record results in the run's JSON and serial log. Amend the criteria in a dated section if needed and register the new hash.

**Serves:** IMG-03 (#150) and D-007. The existing build and battery criteria continue to apply independently.

## Setup

- Boot a fresh `x86_64-efi-rt` fixture from the pinned Debian 13 snapshot with the normal OVMF and RAUC paths, four virtual CPUs and KVM. Configure the guest through the existing seeded hub first-boot path. Record board, accelerator, CPU model, running kernel and TuneD profile.
- Start the runtime checks after the slot-A health gate commits and the guest's first boot reports configured. Allow up to 900 seconds for first-boot configuration and the existing gate timeout for slot commit.
- Use Debian's `linux-image-rt-amd64`, `tuned` and `rt-tests`. The board profile inherits TuneD's packaged `realtime` profile for runtime settings. OneMind controls its kernel command line through the image and keeps TuneD's bootloader plugin disabled.

## Pass and fail

| ID | Check | PASS | FAIL |
|---|---|---|---|
| RT1 | Boot and apply realtime settings | The guest successfully configures and commits slot A. `uname -r` ends in `-rt-amd64` and `uname -v` contains `PREEMPT_RT`. `tuned.service` is active, `tuned-adm active` reports `onemind-site-realtime`, and `sysctl -n kernel.sched_rt_runtime_us` returns `-1` without the test writing the value. | The guest fails to configure or commit, boots a different kernel, or lacks any of the required runtime tuning evidence. |
| RT2 | Measure periodic FIFO scheduling | As root in the guest, `timeout 30s cyclictest --default-system --mlockall --policy=fifo --prio=80 --threads=1 --interval=1000 --loops=10000 --quiet` exits zero. Its summary contains one thread with priority 80, interval 1000 µs and at least 10,000 samples. The harness records its minimum, average and maximum wakeup latency in microseconds. | The command is missing, times out, fails scheduling or memory locking, or its output lacks the required sample count and latency measurements. |

Missing KVM, firmware or fixture files are **BLOCKED** with the reason. A TCG run may help diagnose a failure. The acceptance run requires KVM. QEMU reports measured latency with no performance threshold. The per-unit latency acceptance test on physical hardware remains tracked by #150 and F-25.

## Amendment, 2026-12-01

Debian's `tuned` requires the `polkitd` package. The RT board must preserve root-only authorization for disk and firmware actions. The original tests and standard-board F24 criteria still apply as written.

| ID | Check | PASS | FAIL |
|---|---|---|---|
| RT3 | Polkit authorization service unavailable | `systemctl is-enabled polkit.service` reports `masked`. An explicit request to the system bus to start `org.freedesktop.PolicyKit1` is rejected and a subsequent D-Bus `NameHasOwner` returns false for that service. | The service is unmasked, the activation request succeeds, a name owner exists or the harness cannot query the system bus. |
