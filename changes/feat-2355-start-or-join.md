---
pr: pending
branch: feat/2355-start-or-join
---
The USB installer no longer defaults to hub: pressing Enter at the role prompt (or leaving the LAN page as it opens) installs an unassigned box, and typing hub, worker or leaf still works for unattended installs. The box's setup page now offers two choices, Start a new OneMind (this box becomes the hub) or Join one (a worker or leaf with the join code), and picks neither in advance (founder standard D-047, #2355).
