---
pr: pending
branch: fix/spaces-default-on
---
The Spaces desktop (Modes, Stop, Ask, Legacy, Overview) is now the default desktop for everyone on a real hub, and the word "preview" is gone from the product. A person who prefers the classic layout turns off Spaces desktop in Settings, Desktop; the choice is saved on the box with their Spaces document (new classic_desktop field on /v1/me/spaces, kept apart from the layout so an older slot still reads it) and follows them to every browser. A hub that cannot answer leaves the classic layout, wall displays and kiosk screens are untouched, and the demo browser with no hub still starts classic and remembers its own choice.
