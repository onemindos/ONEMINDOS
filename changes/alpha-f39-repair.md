---
pr: 1704
branch: alpha/f39-repair
---
The k3s image-store repair after a power cut (F39, failure F-48) is now deterministic: it drops the damaged image's unpacked top layer in up to three passes on a fresh containerd listing, records each refused removal in containerd's own words, and checks again after the image is removed. It restarts k3s and says repaired only once that layer is proven gone. Otherwise it records image-not-repaired and names what holds the layer. If a pod still names the same unpacked snapshot two minutes after a repair, settle hands that image in once more, inside the per-boot bound. The power-cut battery's diagnosis now also dumps containerd's snapshots, containers and leases and the settle unit's image-store lines, and the powercut smoke leg now uploads its masked serial log (evidence lines plus the last 400 lines) so a boot that stalls shows why.
