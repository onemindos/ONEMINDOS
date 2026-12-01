# Debian real-time x86 site image

Build with `make image BOARD=x86_64-efi-rt`. This opt-in amd64 board uses the Debian 13 snapshot, Debian's signed PREEMPT_RT kernel and the standard x86 UEFI partition layout. Its RAUC compatibility string identifies updates for this board.

TuneD applies Debian's `realtime` runtime settings at boot. The image assembles its own A/B boot menu and kernel command line, so the board profile disables TuneD's bootloader plugin. The Debian TuneD package depends on `polkitd`. The board masks its service so disk and firmware operations remain root-only.

Run `make realtime BOARD=x86_64-efi-rt` on the Linux KVM build worker with a fresh fixture. This board has its own first-boot check because the standard boards require the polkitd package to be absent. Run it before the general battery, which modifies the fixture disk. The real-time check boots a copy and writes its results to `out/realtime-x86_64-efi-rt/results.json`. It measures wakeup latency in the VM. Per-unit latency acceptance on physical hardware is tracked in [IMG-03](https://github.com/onemindos/ONEMINDOS/issues/150).
