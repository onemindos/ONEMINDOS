---
pr: pending
branch: Zeus-Delacruz/2347-qemu-two-screens
---
CI now proves the box's main screen with two displays (F80, #2347): the desktop first-boot run gives the VM two screens and, on the same boot, unplugs the main one, plugs it back, closes and opens a lid, and picks a main screen in Settings, checking each time that the dashboard's screen moves within seconds and the dashboard is never restarted.
