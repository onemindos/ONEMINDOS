---
branch: alpha/boot-apps
pr: pending
---
Installing a starter app on a box without internet no longer hangs. Asking for an app whose images all ship in the OS image (memos and the other starter apps) answers at once: the on-box image scan, which needs the internet, is left to the approval, which still scans first and then judges the shipped release scan as before. And when a scan job's container image cannot be pulled (a box offline, the scanner never used before), the box stops waiting at the first refused pull instead of sitting until the job's 5- or 25-minute deadline, and says the scan could not run. Found by the first-boot battery (F47) of train alpha-4.

Apps now open on a box whose network has no router (an offline LAN). The gateway reaches an app through its cluster service address, and that needed the box's default route; without one, every app showed "installed but not answering". k3s now starts with its own route for the service network (a dummy link, as k3s's air-gap guide asks), so the LAN address and internet routing are untouched. Found by the first-boot battery (F42) of train alpha-6.
