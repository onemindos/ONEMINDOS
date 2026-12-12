<!-- SPDX-License-Identifier: Apache-2.0 -->
# Release-mode x86 first run on its own display (#2098)

Pre-registered before the harness. This serves the alpha install-to-desktop gate and decisions D-016, D-019, and D-041. Related to #1952.

Use one nested-KVM x86_64-efi VM in a dedicated R530 CI runner. Use the release assembler and USB installer with disposable rehearsal trust and signed UKIs. Boot a blank target disk without a NoCloud seed, test root shell, or guest browser debugging interface. The QEMU framebuffer is the box's screen, as in F36. The harness may read guest text via the serial menu for installation and boot milestones. Account and wizard interactions use the VM's display and input devices.

| Check | Pass condition |
|---|---|
| RF1 | The USB installer writes the blank NVMe target, verifies the disk image against its published build checksum, and requests a reboot. |
| RF2 | After removal of the stick, the installed x86 release version configures the selected hub role, commits slot A, and paints the owner setup page on a non-flat framebuffer. |
| RF3 | The local account setup displays a six-digit challenge on the box, accepts it through the browser, creates the disposable owner, and advances through the recovery kit to the first-run wizard. |
| RF4 | The wizard submits the entered settings and moves from its completion page to the desktop. The visible desktop shows the test box name and opens its search palette with the normal shortcut. |

The run fails if a milestone times out or a check fails. Logs report only stage names and verdicts. Installation and setup codes, recovery material, intermediate frames, and mutable VM disks are private to the throwaway run. Actual firmware enrollment and hardware display acceptance remain separate tests.
