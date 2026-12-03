---
pr: pending
branch: fix/k3s-image-store-repair
---
A power cut while k3s unpacks its images no longer leaves the box unhealthy for good (#1649). Containerd could be left naming image files that never reached the disk, and coredns then stayed in CreateContainerError. While first boot waits for k3s, onemind-k3s-settle now spots an OS pod stuck on a missing image-store file, removes only the damaged images that k3s imports from its own read-only copy on the OS partition, and restarts k3s once so it imports them again. It runs once per boot, records what it removed in /data/onemind/k3s-recovery/last.json and never touches owner data, apps' volumes or k3s's state. New QEMU case F38 deletes a coredns layer and its unpacked files, cuts power and expects coredns Ready within 900 s with that record.
