---
pr: pending
branch: wo/86-programs-know-the-time-zone
---
Every program on the box knows the time zone (WO-86). On a box set to New York the desktop bar showed UTC, five hours ahead, although the box's own clock was right. The bar asks for the zone's name, and the box did not say it anywhere such programs look, because its zone setting is a link to a link. The image now ships `/etc/timezone` as a link to `/data/state/timezone`, one line with the zone's name. Changing the zone changes the setting and the name together, or neither. Every start writes the name again from the setting, so a box set up earlier is right after its first start on this release. First-boot checks F18 and F19 also read the name.
