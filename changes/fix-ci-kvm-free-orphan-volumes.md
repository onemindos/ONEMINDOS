---
pr: pending
branch: fix/ci-kvm-free-orphan-volumes
---
CI-14 KVM runner loop frees disks left behind for a job VM ID after the VM is destroyed. A leftover vm-9111-cloudinit had blocked every clone to that ID for two days (936 failed rebuilds, one runner of six offline). Only that VM ID's volumes are touched, and a volume that cannot be freed stops the clone instead of looping.
