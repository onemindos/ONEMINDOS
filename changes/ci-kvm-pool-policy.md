---
pr: pending
branch: train/lanes-be
---
Return the image, smoke, dataenc, cloud, installer and battery jobs to the `onemind-kvm` pool (KVM_RUNNER=on, trusted events only, hosted fallback), so they run on any pool runner (R530 VMs, droplets) and not only one machine; keep the self-hosted-aware cleanup steps and update the R530 runner test and doc to match.
