---
pr: pending
branch: Zeus-Delacruz/fix-waybar-svg-icons
---
The PC desktop's top bar draws its icons again (dashboard, launchers, alerts, sign out): the image now carries gdk-pixbuf's SVG loader (librsvg2-common), and the build checks it is registered (#2340).
