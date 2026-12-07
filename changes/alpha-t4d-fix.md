---
pr: pending
branch: alpha/t4d-fix
---
The line that says the data came back after an automatic rollback (ONEMIND-DATA-ROLLBACK) now shows on the serial port and the screen. It ran so early in the boot that the boot splash swallowed it on /dev/console, so nobody at the box, and not QEMU battery case T4d, could see that the restore happened before the boot was committed; onemindd now writes it to each console terminal itself, the way the data-disk unlock already does.
