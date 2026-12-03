# The trial box: try OneMind OS in a VM with one command (Lane L5)

A trial box is the real OneMind OS running inside a virtual machine (VM) on your own Mac or PC, so you can try it before you install it on hardware. A VM is a pretend computer that runs in a window. Nothing on it is fake: it starts empty, with honest empty states and the first-boot setup wizard. The trial images come from CI (Lane L1); the "Trial box" label comes from Lane L3.

## The one command per computer

| Your computer | Run this | What it uses |
|---|---|---|
| Mac with Apple silicon | `curl -fsSL https://github.com/onemindos/ONEMINDOS/releases/latest/download/try.sh \| sh` | UTM (free VM app), the `.utm.zip` bundle |
| Linux | `curl -fsSL https://github.com/onemindos/ONEMINDOS/releases/latest/download/try-linux.sh \| sh` | KVM with `virt-install` or `qemu`, the `.qcow2` disk |
| Windows | `irm https://github.com/onemindos/ONEMINDOS/releases/latest/download/try-windows.ps1 -OutFile try-windows.ps1; .\try-windows.ps1` | VirtualBox (OVA) or Hyper-V (VHDX) |

The scripts live in `deploy/try/`. They are the same idea as the Omarchy install line, with these rules (founder, 2026-12-02: low friction, but nothing security-relevant removed):
- They ask before installing a hypervisor (`brew install --cask utm`, `winget install Oracle.VirtualBox`). The answer is y/N and the default is no. There is no silent install, and no script uses `sudo`.
- They download over HTTPS only, check the file's SHA-256 against `SHA256SUMS-trial`, and delete the file and stop if it differs. The checksum list comes from the same place as the file, so it proves the download is whole, not who made it. Signed releases come with the first signed release (Step 5).
- No account, no telemetry, nothing is sent anywhere. Every script has a dry run (`ONEMIND_TRY_DRY_RUN=1`, or `-DryRun` on Windows) that prints what it would install or open and does nothing of the kind.
- The download place is a variable (`ONEMIND_TRY_BASE_URL`, default the GitHub Releases pattern of `onemindos/ONEMINDOS`). Publishing the files there needs Zeus's explicit OK at that time.

## Factory reset on a trial box

A real box needs a passkey (or the sign-in check) to approve a factory reset. A trial VM starts with no passkey, so that rule would block the first reset. Decision: on a box that is in trial mode AND has no passkey enrolled, the reset skips that step-up. Everything else stays: the owner approves it, an agent can never ask for it, and the confirmation phrase must be typed. Once the household sets up a passkey, the full rule applies again, even if the passkey is later removed. A real box never skips anything. The code is `IdentityService.trial_reset_waived` (core), used by the identity guard and the system router guard; each waiver is written to the audit log as `step_up.waived`.

## The lighter trial profile

A trial VM is 4 GB RAM and 2 cores. When trial mode is on, onemind-firstboot writes `/data/onemind/firstboot/trial-light`, and these optional services skip their start (a `ConditionPathExists=!` drop-in, `20-onemind-trial-light.conf`): file sharing (`onemind-smb`), printing (`cups`), UPS monitoring (`onemind-ups`, `onemind-ups-monitor`), disk health (`smartmontools`) and Bluetooth. A VM has no UPS, no real disk to watch and no printer, so nothing is lost. Everything the trial is for keeps running: the gateway, NATS, the mesh, the dashboard, Market, k3s for apps, the firewall, mDNS and the box screen.

To turn the rest on: `touch /data/onemind/firstboot/trial-full` and reboot. A real box never has the light file (a stale one is removed at boot), so it starts everything as before.

## How a trial image marks itself

`os/assemble/trial-images.py` writes `trial = yes` into `onemind.conf` on the image's EFI partition when mtools (`mcopy`, `mtype`) is installed; the CI trial job installs it. It stamps a copy of the disk, never the CI artifact. Without mtools it says so in its output ("not stamped") and the image does not mark itself: add `onemind.trial=1` to the kernel command line instead.

## Honest gaps

- The OVA and UTM files, and `try-windows.ps1`, are untested until someone imports them once. `try.sh` and `try-linux.sh` are tested here against fake downloads and fake tools, not against a real hypervisor.
- The Mac path should be tried once on an Apple-silicon Mac with UTM when main builds the trial images; a friend tries VirtualBox on a Mac. VirtualBox on Apple silicon runs arm64 guests only, so the x86 OVA is for Windows and Intel machines.
- Phone pairing needs the VM on your home network. UTM "Shared" networking and VirtualBox NAT keep it behind the host; use bridged networking (`-Bridged` on Windows) when you want to pair a phone.
- Box export to a real box (#1287) is not built yet.
