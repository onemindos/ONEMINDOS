---
pr: pending
branch: Zeus-Delacruz/debian-troubleshoot-pause-apps
---
Troubleshoot has an owner-only card, Pause installed apps, to find out whether an app causes the trouble. It lists the installed apps it will switch off and names those it leaves out, with the reason. A failed app is never stopped silently: it needs its own approved Stop first, and an app in an unknown state is sent the same way. Before the change the card warns that pausing an installed browser app can close its open windows for everyone. The card shows how many apps the hub confirmed as off, and it resumes exactly the hold the owner reviewed after a fresh identity check. Holds made by name stay. If the account, the apps or a Stop changed after the review, nothing is sent. It uses the existing scoped Stop, Approvals and masked system logs, with no new route, right or package. It works after sign-in only and is not a safe mode (C9, D-029).
