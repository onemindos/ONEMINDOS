---
pr: 1756
branch: alpha/gap-terminal
---
The Terminal app opens a shell on the box: Apps, Terminal now opens the rescue console's owner terminal (port 7443) in a new tab, the one place a shell may live (SEC-TERM-01: never in the gateway, so no agent surface can reach it). Under the founder's password bootstrap (D-046) an owner whose account has no passkey or authenticator yet confirms the session with the account password; once a stronger factor is added the console asks for it again. The console stays LAN-only, needs the owner token and its switch (sudo onemindd rescue terminal enable), records each session's start and end but never what is typed, and closes after 10 quiet minutes. The screen shows how to turn it on and the one line that signs the onemind CLI in.
