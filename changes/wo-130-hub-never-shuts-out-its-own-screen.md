---
pr: pending
branch: wo/130-hub-never-shuts-out-its-own-screen
---
The hub no longer shuts out its own screen. Signing in with name and password at the box's screen and leaving Home open made the hub refuse its own reads for the briefing, count them as wrong sign-ins and pause the screen's address for 15 minutes, so the lock then called the right password wrong. The hub's own reads now keep the place the real request proved, and a valid sign-in that is refused only for its place, or because the box's screen is locked, is no longer counted as a failed guess, so a page left open behind the lock cannot shut the lock out. It is still refused, and wrong passwords, codes and tokens start the pause as before.
