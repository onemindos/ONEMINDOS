---
pr: pending
branch: Zeus-Delacruz/remote-access-page
---
Settings > Remote access (Network & mesh; /settings/remote lands there) shows whether the box is reachable away from home (off, connecting or on, with the last handshake with your relay or the last outside check that passed) and lets an owner turn it on through the home router's port or their own relay (paste the pairing text), turn it off at once, and run the live test. The page is only a client of the owner API (/v1/mesh/reach): a shared agreement file, tested against both the page and the real API, keeps their fields, methods and refusals (not an owner, no passkey, a bad pairing text, a method the box does not offer) the same.
