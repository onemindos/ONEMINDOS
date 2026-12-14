---
pr: pending
branch: Zeus-Delacruz/phone-relay-pin
---
The Android phone app reaches your box away from home through your own relay. Once signed in it reads the relay from Remote access and, when no home or mesh address answers, reaches the box at its own name through the relay's public address. For the box's names only the box certificate this phone paired with counts, never one the phone's system or a user trusts: a relay with its own, another box's or any public certificate never sees a request. A relay at a home or mesh address is never used. iPhone does not use the relay yet, because its pin does not cover the app's own connections.
