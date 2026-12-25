---
pr: pending
branch: wo/135-starting-page-opens-the-dashboard
---
A box whose screen is ready before OneMind itself now opens the dashboard on its own. Before, the page "OneMind is starting" stayed on the screen for ever after a slow start: it asked OneMind every second whether it was ready, but the browser threw the answer away, because the answer was marked as meant for OneMind's own pages only and the waiting page is a file in the image. The one answer that says "I am running" is now marked as readable by any page, and only for a program on the box itself that asks for localhost. Other computers and every other address of the hub get the same answer as before. The first-boot test of the box's screen now holds OneMind back on purpose and checks that the page moves on.
