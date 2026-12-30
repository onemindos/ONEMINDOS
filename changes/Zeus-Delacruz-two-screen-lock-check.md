---
pr: 2616
branch: Zeus-Delacruz/two-screen-lock-check
---
The displayed first-boot check now also looks at two screens. After all its other checks it starts the same test disk once more with a second monitor plugged in, and proves that both screens are covered before sign-in and after a wrong password, and that both open after the right one (F97). It then makes the desktop's Lock command fail once inside that test machine and checks that the person is told so and that the next Lock works (F98). F98 says "not applicable" on an image that does not have that notice yet. When a check of the displayed run fails, the test now also keeps that boot's journal, without passwords, tokens or codes. The slow-start check (F96) now expects the exact address the desktop's browser gets since it tells its page about the box's own bar, and says which starting-page address it saw when that differs. Tests only: nothing on the box changes.
