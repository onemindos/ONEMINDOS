---
pr: pending
branch: fix/first-setup-clean-store
---
A hub whose first setup was cut short by a power cut now starts k3s with a clean image store: before k3s's first start of that boot, the k3s repair step moves containerd's store (/data/k3s/agent/containerd) aside and deletes it, so k3s imports and unpacks every image again from the OS's own copy instead of crashing image by image on files the cut left half-written. It only does this while the first setup has never completed (a new k3s-settled-once marker, written with k3s-settled and never removed, remembers that it has), on a hub with no owner workloads, no k3s import cache and the OS's image copy present, at most twice in all; the cluster, the owner's data, the apps' volumes and the agent's certificates are never touched, and the image repair that reacts to stuck pods stays as the second line of defence.
