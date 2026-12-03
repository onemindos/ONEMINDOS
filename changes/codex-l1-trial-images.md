---
pr: pending
branch: codex/l1-trial-images
---
Trial VM images from CI (Lane L1). A new os/assemble/trial-images.py turns the arm64-efi image into a UTM bundle for Apple-silicon Macs and the x86_64-efi image into an OVA (VirtualBox, VMware) and a VHDX (Hyper-V), each with the qcow2 and a SHA256SUMS-trial file; it checks the source image against its SHA256SUMS first. A new trial job in the image workflow runs it only on push to main, the nightly and a dispatch that ticks trial (never on a pull request), and uploads the files as workflow artifacts only: no release, no signing. Also saves the surfaces-beyond-desktop table (Watch and Car groundwork rows included) in docs/learning. The OVA and UTM files are unverified on the real programs until imported once.
