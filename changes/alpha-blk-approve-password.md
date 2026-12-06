---
pr: pending
branch: alpha/blk-approve-password
---
Password-only approvals for now (D-045, founder 2026-12-06; authenticator follow-up #1735). An owner who set up the box with a username and password only can approve installs, a time zone change, a restart and other L1 requests by typing the account password again, once per approval, at home. The dashboard and the phone app ask for the password when the box offers it, and first-run setup says so. Same failure limits and lockout as password sign-in, audited with approval password. Everything that needs a proven key (destructive, physical, security settings, adding keys or people) stays refused with a plain message.
