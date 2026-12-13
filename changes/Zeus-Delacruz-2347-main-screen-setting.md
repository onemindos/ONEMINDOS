---
pr: 2353
branch: Zeus-Delacruz/2347-main-screen-setting
---
The owner can pick the box's main screen, where the dashboard, its setup code and sign-in open (#2347): Settings > Appearance > Display has a Main screen choice (Automatic by default) and says which screen the dashboard shows on now, `onemind system display set --main-screen` does the same, and PUT /v1/system/display takes main_screen. Only a connected monitor can be picked; the saved choice is kept in /data, so it survives reboots and updates, and stays while its monitor is unplugged. Two monitors of one model without serial numbers are listed by their connectors, so the owner can tell them apart.
