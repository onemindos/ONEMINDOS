---
pr: pending
branch: alpha/install-e2e
---
A boot test now installs an app from start to finish on the booted hub (F42): a tiny busybox web page from the image k3s already ships, filed as app.install, approved by the owner, running, opened through the gateway's app proxy, then removed and gone, with no AppArmor refusal of the gateway meanwhile. The two smaller AppArmor refusals from the alpha live review are gone: onemindd no longer starts root's login shell every 30 minutes (it touched /dev/tty), and the host helper no longer runs chronyc where it cannot reach chronyd (the call could never work and only left a refusal). A second boot test (F43) fails on any refusal of onemindd or onemind-host.
