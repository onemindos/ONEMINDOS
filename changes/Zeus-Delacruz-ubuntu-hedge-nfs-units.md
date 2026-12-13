---
pr: pending
branch: Zeus-Delacruz/ubuntu-hedge-nfs-units
---
The Ubuntu 26.04 hedge image builds again. The image turns off only the NFS and rpcbind units its nfs-common actually ships (Ubuntu 26.04 dropped nfs-blkmap.service, and disabling a missing unit stopped the build silently every night since early December). A unit that exists and cannot be disabled still fails the build, now with its error shown.
