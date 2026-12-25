---
pr: pending
branch: wo/134-boot-lock-test
---
The test that checks that the box's screen starts locked (F84) no longer passes or fails by luck, and it sees more. It read the session's "locked" file once, right after the lock program appeared, while that file comes up to three quarters of a second later. It now waits up to 5 seconds for the file. It is also new that nothing with a window (browser, terminal, file manager, launcher, bar or dashboard) may run before that file says the screen is locked; a program that cannot be named fails the test. A small recorder watches this on the test machine from before the sign-in service starts, and its times are kept with the result. A test only: nothing in the image changes.
