---
pr: pending
branch: sec/self-service-write-scope
---
An API token now needs a write scope to call any write route, including self-service routes (sign-in settings, your profile, your map scenes, the box screen lock) and routes a read scope used to open (acknowledge an alert, mark notifications read). A read-only token, such as the nightly lab walk's, can only read. Your own dashboard, phone and desktop app sessions work as before.
