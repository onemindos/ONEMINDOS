---
pr: pending
branch: codex/G2-phone-map
---
The phone Map tab now draws a real map with MapLibre Native (MIT licence), reading only offline map areas the phone downloaded from the box's own map packs, and shows the live asset layer from the event stream on top. A new Offline map areas card lists the box's packs, downloads one into the phone's private storage (size checked, never drawn half done), and removes it again; the phone can also show where it is, kept on the phone. Without a kept area the existing plan view stays, with no sample data. Sending the phone's position back to the box for Find is not part of this change.
