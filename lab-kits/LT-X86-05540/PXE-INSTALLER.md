# x86 PXE installer lab

This procedure reproduces the CT 100 lab wrapper from [#2315](https://github.com/onemindos/ONEMINDOS/issues/2315). It uses the optical installer built in [#2242](https://github.com/onemindos/ONEMINDOS/pull/2242) as the HTTP payload. The PXE overlay is staged separately from the shipping installer pipeline.

## VM 708 comparison

On 2026-12-12, the disposable R530 VM 708 used an emulated `e1000e` NIC and OVMF with Secure Boot enforcing. CT 100 offered both wrappers over the same VM-MAC-scoped proxy-PXE path. The old diagnostic wrapper loaded its initramfs and initialized `e1000e`, then PID 1 exited with `exitcode=0x00000200` before any installer HTTP request. Debian had no `local-top/ORDER` file to source. [Original diagnosis](https://github.com/onemindos/ONEMINDOS/issues/2315#issuecomment-7588703114)

CT 100 logged `GET /installer.iso HTTP/1.1` with status 200 for the repaired wrapper. The guest console showed the following milestones and reached the disk menu with one disposable NVMe. No disk was selected or written. VM 708 was stopped, its original EFI variables and arguments were restored, and the temporary CT 100 listeners and firewall rules were removed.

```text
EFI stub: UEFI Secure Boot is enabled.
ONEMIND-NETBOOT: NIC driver bound: e1000e
ONEMIND-NETBOOT: interface selected: eth0
ONEMIND-NETBOOT: requesting DHCP lease
ONEMIND-NETBOOT: DHCP lease acquired on eth0
ONEMIND-NETBOOT: HTTP fetch started
ONEMIND-NETBOOT: HTTP fetch finished
ONEMIND-NETBOOT: checking ISO SHA-256
ONEMIND-NETBOOT: ISO SHA-256 verified
ONEMIND-NETBOOT: mounting installer root
ONEMIND-NETBOOT: root mounted: ISO9660 on /dev/loop0
ONEMIND-NETBOOT: handing off to installer
ONEMIND-INSTALLER: secure boot state=on
ONEMIND-INSTALLER: ready disks=1
```

The rehearsal-signed wrapper used for this run had SHA-256 `1fd2c938659b8e4b6d672c96865179bd86452becc3d17b24f38b5f0445501982`. A different signer or lab HTTP URL changes the wrapper digest.

The payload source was `fbcae4e831d2015ba46c8d34ebc24efe447eda1b` with drafts #2189, #2185 and #2187. Its ISO SHA-256 is `226b63837b64f4b102ebc081d69da05251111084d13ca683e62cd0973b886c83`. The [December 10 lab proof](https://github.com/onemindos/ONEMINDOS/issues/2315#issuecomment-7589036790) used the same ISO.

## Rebuild the lab wrapper

Run on a Debian 13 x86-64 lab builder with `busybox-static`, `cpio`, `gzip`, `coreutils`, `initramfs-tools-core`, the base initramfs's decompressor, `systemd-ukify`, `systemd-boot-efi`, and `sbsigntool`. Mount the installer ISO read-only and set `ISO_ROOT` to its mount point. Set `INSTALLER_ISO` to the same ISO file, `ISO_SHA256` to the verified ISO checksum, `PXE_HTTP_URL` to the URL serving that file on the lab LAN, and `PXE_OUT` to an empty output directory.

Use the base initramfs from that ISO. The wrapper checks for the Realtek PHY and Ethernet modules (`realtek`, `libphy`, and `r8169`), Intel modules (`e1000e` and `igc`), and `rtl_nic` firmware. The installer recipe includes Debian's `firmware-realtek`. For the older checksum-pinned ISO above, extract a verified Debian `firmware-realtek` package with `dpkg-deb -x` and pass its `usr/lib/firmware/rtl_nic` directory as the optional seventh argument. The overlay supplies an `ORDER` file for each phase. Debian [sources those dispatchers](https://manpages.debian.org/trixie/initramfs-tools-core/initramfs-tools.7.en.html) to run the fetch before mounting root and report the hand-off after the ISO is mounted.

The hook prefers `BOOTIF=01-aa-bb-cc-dd-ee-ff` and also accepts `pxe_mac=aa:bb:cc:dd:ee:ff`. Without a boot MAC it raises the supported wired links and selects the first with carrier. The selected interface supplies the DHCP lease.

From the repository root, build the combined initramfs and sign a unified kernel image (UKI) with the existing lab signer. Set `LAB_SIGNING_KEY` and `LAB_SIGNING_CERT` to the owner-controlled local rehearsal signing inputs. Keep signing inputs outside the checkout and use only the public certificate in the disposable guest's Secure Boot trust store.

```bash
cmdline='root=/dev/loop0 rootfstype=iso9660 ro rootwait console=ttyS0,115200n8 console=tty0 loglevel=6 nomodeset systemd.show_status=1'

bash lab-kits/LT-X86-05540/build-pxe-initramfs.sh \
  "$ISO_ROOT/boot/initrd.img" /usr/bin/busybox "$INSTALLER_ISO" "$ISO_SHA256" \
  "$PXE_HTTP_URL" "$PXE_OUT/initrd.img"

PYTHONPATH=os/assemble python3 -c 'import sys; import uki; uki.build_unsigned_uki(*sys.argv[1:])' \
  "$ISO_ROOT/boot/vmlinuz" "$PXE_OUT/initrd.img" "$cmdline" \
  "$ISO_ROOT/usr/lib/os-release" "$PXE_OUT/unsigned.efi"
sbsign --key "$LAB_SIGNING_KEY" --cert "$LAB_SIGNING_CERT" \
  --output "$PXE_OUT/onemind-lab-pxe.efi" "$PXE_OUT/unsigned.efi"
sbverify --cert "$LAB_SIGNING_CERT" "$PXE_OUT/onemind-lab-pxe.efi"
sha256sum "$PXE_OUT/onemind-lab-pxe.efi"
```

Serve the EFI via IPv4 proxy-PXE/TFTP and the unchanged ISO via lab-only HTTP. Keep the routed LAN's regular DHCP server in charge of leases, and scope proxy replies and HTTP access to the disposable VM's MAC. Use a single wired `e1000e` VM NIC and boot OVMF with Secure Boot enforcing.

Keep `console=tty0` last so initramfs diagnostics and the recovery shell appear on screen. The kernel also sends `ONEMIND-NETBOOT` milestones to the configured serial console. Check for the bound driver, selected interface, DHCP lease, HTTP start and finish, SHA-256 verification, read-only root mount, and installer hand-off. A failed step reports its name and opens Debian's initramfs recovery shell.

Check the VM's HTTP GET and the console disk menu. Leave the menu without selecting a disk, stop the VM and both lab services, and remove the temporary firewall rules. Redact LAN addresses, MACs, and any installer access code from shared evidence.
