<!-- SPDX-License-Identifier: Apache-2.0 -->
# test/qemu: boot tests

The QEMU harnesses boot the real image and check it against pre-registered criteria
(`CRITERIA*.md`, hashes in `PREREGISTRATION.sha256`; never edited to make a result pass).

| Harness | Criteria | Make target |
|---|---|---|
| `run-tests.py` | CRITERIA.md (T1-T11), then CRITERIA-DATAFAIL.md (TD1-TD3, data disk failure; when `UPTO` is T5 or later); with the same condition CRITERIA-NAS.md (TN0-TN2, SMB and NFS client loopback mounts, `nasmount.py`) right after T1 | `make battery` |
| `firstboot.py` | CRITERIA-FIRSTBOOT.md (F0-F4) | `make firstboot` |
| `twoscreens.py` | CRITERIA-TWO-SCREENS.md (F97 the lock on two screens, F98 a lock that fails once says so) | `make firstboot FDESKTOP=1` (called by `firstboot.py`, last) |
| `powercut.py` | CRITERIA-FIRSTBOOT.md §21, §22 and §25 (F26-F28 and F33, power cut in the first minute, corrupt k3s state repaired, agent certificates repaired alone, k3s held while the owner decides, owner-approved reset) | `make powercut` |
| `firewall.py` | CRITERIA-FIREWALL.md (FW1-FW4, port scan from a second VM) | `make firewall` |
| `bootlock.py` | CRITERIA-BOOTLOCK.md (B1-B6, GRUB menu lock) | `make bootlock` |
| `sysextguard.py` | CRITERIA-SYSEXT.md (T-W19-01, X0-X7: only signed host extensions merge, after reboot and slot switch) | `make sysextguard` |
| `updatesigned.py` | CRITERIA-UPDATE-SIGNED.md (US0-US6: a ceremony-shaped throwaway TUF root in the image, channels published with `os/update/tuf-repo.py` and served over HTTP; the good update installs and passes health; tampered, untrusted-key, wrong-RAUC-key, replayed and older updates are refused) | `make update-signed` (remakes the fixtures with `SIGNED=1`) |
| `memorypressure.py` | CRITERIA-MEMORY.md (M0-M1: 6 GiB hog on an 8 GiB hub VM, control plane must stay up) | `make memory-test` |
| `cloudboot.py` | CRITERIA-CLOUD.md (C0-C6) | `make cloud-test` |
| `installer.py` | CRITERIA-INSTALLER.md (I1-I5) | `make installer-test` |

## Fail fast

`failfast.py` watches the serial console while a harness waits (kernel panic, emergency mode, a OneMind unit
that failed to start or restarts in a loop, a OneMind Python traceback). The first-boot, cloud and installer
harnesses abort at once with a `HARNESS FAIL ... fatal sign ...` line instead of waiting out the 15 to 30 minute
timeouts, and when `/healthz` never answers they print the gateway journal (`journalctl -u onemind-gateway`)
into the log. The T-battery does not use it: T6 and T7 panic and fail units on purpose. Unit tests:
`test/unit/test_qemu_failfast.py`.

## Local first boot

Run F0-F4 on your own PC before pushing (the same steps as the `smoke` job in `image.yml`). Needs Docker and
`/dev/kvm`; on Windows use WSL2 Debian (enable nested virtualization; `ls -l /dev/kvm` must exist).

```sh
# inside WSL (or any Linux), in a clone on the Linux filesystem, not under /mnt/c (CRLF breaks the scripts)
sudo apt install -y docker.io make python3
sudo service docker start
git clone https://github.com/onemindos/ONEMINDOS.git ~/onemindos && cd ~/onemindos
git checkout <your branch>
make local-firstboot          # or: test/qemu/local-firstboot.sh BOARD=x86_64-efi FUPTO=F4
```

It builds the rootfs and tools image (a first build takes a while; later builds use the Docker cache), makes the
fixtures and runs `make firstboot` under KVM. Result: a PASS/FAIL line per F-test, `out/firstboot-x86_64-efi/results.json`
and the console log `out/firstboot-x86_64-efi/serial.log`. On a failure the log ends with the gateway journal.

### How F84 watches the screen's lock

F84 (`make firstboot BOARD=x86_64-efi FDESKTOP=1`, CRITERIA-FIRSTBOOT.md sections 56 and 73) restarts the box and asks: was
the screen locked before anything on it could be used? The session says "locked" in a small file, so the test needs to know
what was running before that file said so. Looking from outside after the start is too late. So `lock_recorder.py` runs on
the box during that one start, from before the sign-in service on. About every 10 ms it reads the file, lists the screen
account's programs, and reads the file again. A program seen in a look that ended without "locked" came before it. If both
turn up in the same look, the kernel's own times for the two decide, and a tie counts against the program.

The image is not changed: QEMU hands systemd the recorder's unit when the virtual machine is started, and the unit does
nothing until F84 puts the recorder on the data disk. The whole recording is in F84's line in `results.json` (`RECORD`).

### How F97 watches two screens

QEMU gives the box one display card with two sockets. Only the first has a monitor when QEMU runs without a window, so the
test plugs the second one in, over a VNC server that listens on a file in the work folder and never on the network. After
that `twoscreens.py` asks QEMU for a picture of each socket by name. A picture alone proves little: it can be old, or show
the other screen. So the box also draws its own small copy of each screen, and the two must match before a picture counts.
The two screens have different sizes, so one can never stand in for the other.

The desktop has no wallpaper, so an open second screen with nothing on it is simply black, and black is also what a broken
picture looks like. That is why the test puts a window of its own, half orange and half blue, on the second screen after the
sign-in: only when that window can be seen does the second screen count as open. GTK paints it from two style colours,
because the image has no cairo binding for Python. When the window does not come up, F97 fails and prints what it said.

An earlier check (F82) leaves a one-minute idle lock on the test disk. For this one boot the test sets it to an hour and puts
the saved setting back at the end, so that a slow machine is not mistaken for a lock that did not open. A lock that comes up
all the same is named in the result.

When any check on the displayed run fails, `firstboot.py` saves the journal of that boot as `journal-<case>.txt` in the work
folder, before the disk is removed. Passwords, tokens and codes are taken out inside the guest first.
