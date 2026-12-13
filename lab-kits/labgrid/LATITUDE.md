<!-- SPDX-License-Identifier: Apache-2.0 -->
# Latitude 5540 labgrid controls

The reserved place uses AMT for power, Serial-over-LAN (SOL) for text, KVM for video, and the [existing Latitude PXE wrapper](../LT-X86-05540/PXE-INSTALLER.md) for network boot. In labgrid 26.0 the external drivers run their commands in the client process. Run the hardware strategy inside CT 120, where the only bridge key lives. The Mac can run signed-in pytest separately.

## Set up the bridge

In CT 100, install `meshcentral-dispatch.sh`, `meshcentral-latitude.cjs`, `boot-screen.cjs`, `pxe.sh` and `ssh-ingress.sh` under `/opt/onemind-latitude/`, owned by root. Make the shell scripts executable. The helper uses the existing pinned MeshCentral install, Chromium headless shell, Playwright and Tesseract from the Latitude proof. Set root-only files in `/etc/onemind-latitude/` with the existing exact MeshCentral node ID (`mesh-node`), the approved local account ID (`mesh-account`) and the Latitude's onboard MAC (`mac`). Keep these site details out of Git.

Set up two matching SSH configurations.

1. In CT 120, generate a dedicated SSH key at `/etc/labgrid/latitude_ed25519`. Install `latitude-control` in `/usr/local/bin/`. Copy `latitude-ssh.conf.example` to `/etc/labgrid/latitude-ssh.conf`, set `HostName` and pin CT 100's existing public host key in `latitude_known_hosts` with the key name `[<CT100-LAN-IP>]:2222`.
2. In CT 100, install `sshd.conf.example` as `/etc/onemind-latitude/sshd_config`, set `ListenAddress` to its LAN address, and add `AllowUsers root@<CT120-LAN-IP>`. Put the new public key in `/etc/onemind-latitude/authorized_keys` with options `restrict,from="<CT120-LAN-IP>",command="/opt/onemind-latitude/meshcentral-dispatch.sh"`. In `ssh-source` place CT 120's IP and MAC on one line. Use stable LAN leases. Enable `latitude-sshd.service` from this kit. Its firewall rule accepts TCP 2222 only for that source IP and MAC. Its stop hook removes the rule.
3. From CT 120 run `latitude-control status`. To capture video, save `latitude-control screenshot` stdout to a private PNG. The screen may be blank if the display is asleep. Review any capture for setup codes and device identifiers before sharing it.

Each operation uses MeshCentral's local login-token utility. The token stays in a pipe and process memory inside CT 100. Power requests use the local control API. KVM and SOL use MeshCentral's Intel AMT browser relay. The SOL stream is read-only. MeshCentral holds the device password. This bridge uses the single enrolled Latitude ID and gives CT 120 no general SSH shell.

Power-off is disabled because the Latitude lost AMT reachability in the off state. Use `labgrid-client power cycle` for an AMT reset, or reboot from OneMind. After Zeus changes the firmware power setting and supervises a cold-power proof, the root-owned CT 100 file `/etc/onemind-latitude/allow-power-off` can contain `yes` to allow cold shutdowns.

## Network boot and cleanup

Stage the build's prepared wrapper as `/var/lib/onemind-latitude-pxe/tftp/onemind-lab-pxe.efi` and its verified ISO as `/var/lib/onemind-latitude-pxe/http/installer.iso` in CT 100. The wrapper must use the CT 100 LAN HTTP address on port 18080 and embed the checksum for that ISO. The transient unit offers both files to the saved Latitude MAC. It stops both listeners and removes its own firewall rules on stop or after 50 minutes.

In CT 120 acquire `latitude-5540` before starting. Zeus sets Onboard NIC (IPv4) ahead of the NVMe in the Dell boot order. Use `latitude.yaml` with `LatitudeStrategy`. Its `pxe` transition opens the console, starts the scoped services and resets the Latitude to use that boot order. After `pxe`, the `booted` transition stops PXE and resets again so the firmware can fall through to the internal drive. If BIOS setup, the Dell boot selector or Admin Unlock appears, the strategy stops with a private screenshot for Zeus. A test calls `close_pxe()` in its cleanup and releases the place. Zeus controls the BIOS and boot menus.

The existing VM wrapper uses `ttyS0`. Confirm the Latitude's real AMT serial device on the lab image before adding a serial-console kernel argument or enabling a lab-only serial getty. A connected MeshCentral SOL session alone does not establish that the installed OS writes to the port.
