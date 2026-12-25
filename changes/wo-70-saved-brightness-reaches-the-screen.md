---
pr: pending
branch: wo/70-saved-brightness-reaches-the-screen
---
A brightness saved in Settings, Display now has a way to the panel of a box that shows the OneMind desktop on its own screen: when the screen session starts and within seconds of each change. Before, the background service that may write the backlight could not see the desktop's session, and the session's own program was not allowed to write it, so the number was saved and nothing happened. The session now asks logind, the part of Debian that manages who is at the screen, to set it. No account gets a new right and no sandbox changes. If the brightness cannot be set, the system log says so in one line with the command's exit code. The kiosk works as before. The proof on a real panel is done on a laptop, because no virtual machine has a backlight.
