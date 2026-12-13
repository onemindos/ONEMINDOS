---
pr: pending
branch: Zeus-Delacruz/2347-move-dashboard
---
When the box's main screen changes while the old one is still on (the lid opens, the owner picks another screen, a chosen monitor comes back), the desktop's dashboard now moves to the new main screen (#2347): onemind-display turns the old main screen off for one poll in the same step that puts the new one at 0,0, so labwc moves its windows across, and turns it back on to the right.
