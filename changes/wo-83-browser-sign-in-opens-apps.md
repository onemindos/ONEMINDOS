---
pr: pending
branch: wo/83-browser-sign-in-opens-apps
---
The hub's half of a sign-in that lasts. Someone who signed in with a browser can open installed apps: the sealed app credential then holds only the id of their session, and every use of it is checked again at the identity service, so signing out, revoking, disabling the account or changing the password closes the apps at once, open WebSockets included. App traffic does not keep a sign-in alive. A signed-in page can lock its own session (POST /v1/auth/session/lock): every route but signing out and the locks then answers 401 session_locked, and signing in again in that browser ends the locked session. Nothing on screen changes yet; the dashboard uses this in WO-79.
