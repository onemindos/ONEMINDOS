---
pr: pending
branch: Zeus-Delacruz/installer-sb-step-blocking
---
The installer Secure Boot test (I6 key enrolment in setup mode, I8 signed stick) now fails CI when it fails. It was non-blocking until both had passed on CI, which they did after PR #2450.
