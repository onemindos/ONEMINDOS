---
pr: pending
branch: alpha/gap-terminal
---
The Terminal app works: the owner opens a real shell on the box from the dashboard (Apps, Terminal), drawn with xterm.js. It logs in as the box's admin account through Debian's own login program, the same way the console and SSH do, so the session shows in the system's login records. Before each session the gateway asks for a fresh sign-in check (password and authenticator code, or a passkey), gives a one-minute ticket that works once, and never gives one to an agent, an app or an API token. The start and end of every session are written to the audit log (never what is typed), a session closes after 15 quiet minutes and after 8 hours at most, and at most four run at once. When a box cannot open a shell the screen says why. The onemind CLI is ready inside the shell (the screen shows the one line that signs it in), and `onemind terminal status` reports whether the box can open one.
