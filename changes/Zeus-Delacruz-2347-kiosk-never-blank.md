---
pr: pending
branch: Zeus-Delacruz/2347-kiosk-never-blank
---
The box's screen is never a blank or error page at first boot (#2347): when the gateway is late, the kiosk and the desktop open a "OneMind is starting" page from the image that checks every second and opens the dashboard as soon as the box answers (the all-in-one used to show Chromium's localhost error page after a 60 second wait). The desktop's kiosk mode (cage in the user's session) now also shows the dashboard on the main screen only.
