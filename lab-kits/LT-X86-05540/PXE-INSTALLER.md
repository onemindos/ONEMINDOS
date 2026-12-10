# Latitude PXE installer lab

This procedure reproduces the CT 100 lab wrapper from [#2315](https://github.com/onemindos/ONEMINDOS/issues/2315). It uses the optical installer built in [#2242](https://github.com/onemindos/ONEMINDOS/pull/2242) as the HTTP payload. The PXE overlay is staged separately from the shipping installer pipeline.

## VM 708 result

On 2026-12-10, the disposable R530 OVMF VM 708 booted the rehearsal-signed wrapper over IPv4 PXE with Secure Boot enforcing. It obtained a DHCP lease, downloaded and verified the installer ISO, and reached the OneMind console disk menu. The menu reported Secure Boot on and showed the VM's NVMe. No disk was selected or written. D-Bus and Avahi reported startup failures, and the proof covers the console menu. VM 708 was stopped and retained in `ai-lab`. The temporary PXE and HTTP listeners and VM MAC firewall rules were removed.

The payload source was `fbcae4e831d2015ba46c8d34ebc24efe447eda1b` with drafts #2189, #2185 and #2187. Its ISO SHA-256 is `226b63837b64f4b102ebc081d69da05251111084d13ca683e62cd0973b886c83`. The signed wrapper tested in the VM had SHA-256 `2bb760964e0fa081ad299bf113190919b643806db0397b1813f836425f761124`. A new certificate or HTTP URL changes the wrapper digest. The physical Latitude install is on hold until Zeus gives the go-ahead. See the [proof status in #2315](https://github.com/onemindos/ONEMINDOS/issues/2315#issuecomment-7589036790).

## Rebuild the lab wrapper

Run on a Debian 13 x86-64 lab builder with `busybox-static`, `cpio`, `gzip`, `coreutils`, `systemd-ukify`, `systemd-boot-efi`, and `sbsigntool`. Use the checksum-pinned ISO above. Mount it read-only and set `ISO_ROOT` to its mount point. Set `INSTALLER_ISO` to the same ISO file, `PXE_HTTP_URL` to the URL serving that file on the lab LAN, and `PXE_OUT` to an empty output directory. The ISO's base initramfs supplies the Debian dispatcher and kernel modules. The overlay registers the fetch hook in `local-top/ORDER`, uses a canonical `busybox` basename, and opens the verified ISO with a read-only loop device.

From the repository root, build the combined initramfs and sign a unified kernel image (UKI) with the existing lab signer. Set `LAB_SIGNING_KEY` and `LAB_SIGNING_CERT` to the owner-controlled local rehearsal signing inputs. Keep signing inputs outside the checkout and use only the public certificate in the disposable guest's Secure Boot trust store.

```bash
iso_sha=226b63837b64f4b102ebc081d69da05251111084d13ca683e62cd0973b886c83
cmdline='root=/dev/loop0 rootfstype=iso9660 ro rootwait ip=:::::eth0:dhcp net.ifnames=0 biosdevname=0 console=ttyS0,115200n8 console=tty0 earlyprintk=efi,keep ignore_loglevel log_buf_len=4M debug=vc nomodeset systemd.show_status=1'

bash lab-kits/LT-X86-05540/build-pxe-initramfs.sh \
  "$ISO_ROOT/boot/initrd.img" /usr/bin/busybox "$INSTALLER_ISO" "$iso_sha" \
  "$PXE_HTTP_URL" "$PXE_OUT/initrd.img"

PYTHONPATH=os/assemble python3 -c 'import sys; import uki; uki.build_unsigned_uki(*sys.argv[1:])' \
  "$ISO_ROOT/boot/vmlinuz" "$PXE_OUT/initrd.img" "$cmdline" \
  "$ISO_ROOT/usr/lib/os-release" "$PXE_OUT/unsigned.efi"
sbsign --key "$LAB_SIGNING_KEY" --cert "$LAB_SIGNING_CERT" \
  --output "$PXE_OUT/onemind-lab-pxe.efi" "$PXE_OUT/unsigned.efi"
sbverify --cert "$LAB_SIGNING_CERT" "$PXE_OUT/onemind-lab-pxe.efi"
sha256sum "$PXE_OUT/onemind-lab-pxe.efi"
```

Serve the EFI via IPv4 proxy-PXE/TFTP and the unchanged ISO via lab-only HTTP. Keep the routed LAN's regular DHCP server in charge of leases, and scope proxy replies and HTTP access to the disposable VM's MAC. Use a single wired VM NIC and boot OVMF with Secure Boot enforcing. Check for the VM's HTTP GET, the verified ISO message, and the console disk menu. Leave the menu without selecting a disk, stop the VM and both lab services, and remove the temporary firewall rules. Redact LAN addresses, MACs, and any installer access code from shared evidence.
