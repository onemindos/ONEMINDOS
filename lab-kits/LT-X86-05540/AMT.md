<!-- SPDX-License-Identifier: Apache-2.0 -->
# Latitude 5540 lab console over Intel AMT

Use this console to observe the Dell boot failure in #1951. Intel Active Management Technology (AMT) gives the lab a keyboard, video and mouse (KVM) console before the operating system starts.

## Prepare the lab server

1. On Proxmox VE 9, download `debian-13-standard_13.6-1_amd64.tar.zst` with `pveam`. Create an unprivileged CT named `meshcentral` in the lab pool with one core, 1 GiB RAM, an 8 GiB disk, a bridged DHCP interface and autostart. Check host memory with `free -g` before startup and after setup. Keep at least 4 GiB available and record any host changes in the lab's change log.
2. Install MeshCentral 1.3.2 from npm with `npm install --save-exact --omit=dev meshcentral@1.3.2` using Node.js 24.24.0. Run MeshCentral as a dedicated systemd service user with permission to bind TCP 443. Keep its config and data accessible only to the service user and root.
3. Use MeshCentral's generated TLS certificates. In its config, set `settings.LANonly` to `true`, `settings.port` to `443`, and both `settings.redirPort` and `settings.mpsPort` to `0`. Set `settings.selfUpdate` and `settings.autoBackup` to `false` to keep the installed release pinned and avoid automatic copies of the lab database. Set `domains[""].newAccounts` to `false`. That release allows the first account to register as site admin and closes self-registration after it exists.
4. Filter guest ingress so TCP 443 accepts only the lab LAN and traffic from the existing Tailscale subnet router. Keep DHCP renewal working and leave public port forwarding off. Verify the sign-in page and the guest's HTTPS connection to the Dell's AMT interface on TCP 16993 before handing over the console.

## Enroll the Dell

1. On the lab LAN or approved Tailscale subnet route, open `https://<meshcentral-lan-ip>/`. Verify the presented certificate with the lab operator. Select **Create one**, fill in the form, and select **Create Account**.
2. Under **My Devices**, select **Add Device Group**. Set **Type** to **Intel AMT only, no agent**, name the group **Intel AMT only**, and select **OK**.
3. Beside the new group, select **Add Local**. In **Device Name**, enter `Latitude 5540`. In **Hostname**, enter the Dell's AMT IP address without a port. In **Username**, enter `admin`. The owner types the AMT credential directly into **Password**.
4. Under **Security**, select **TLS security required**, then select **OK**. MeshCentral uses TCP 16993 for this direct TLS connection.

## Record the proof

After the owner authorizes the proof run, read the power state, view the KVM screen and mount a small rescue ISO through storage redirection. Unmount the test ISO when finished. This proof run ends before booting the ISO, installing an OS or erasing any disk. Wait for #2191 to land and the owner to authorize a separate network-boot run. Record the observations against #1951 with addresses and credentials removed.

The published Intel AMT guide covers [agentless groups and Add Local](https://docs.meshcentral.com/intelamt/#meshcentral-group-types). The pinned release implements [first-account registration](https://github.com/Ylianst/MeshCentral/blob/1.3.2/webserver.js) and the [TLS option in Add Local](https://github.com/Ylianst/MeshCentral/blob/1.3.2/views/default.handlebars).
