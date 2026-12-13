---
pr: pending
branch: Zeus-Delacruz/2347-main-screen-rule
---
The box's screen now picks one main screen and opens the dashboard there (#2347): the owner's choice, else an external monitor while a laptop's lid is closed, else the built-in panel, else the first output. onemind-display puts it at 0,0 so the pointer and every new window start on it, turns a closed lid's panel off, shows only the main screen in kiosk mode (cage stretched the dashboard over every screen), follows plugs and unplugs every 3 seconds, and runs once before the desktop's first window.
