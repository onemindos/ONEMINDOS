---
pr: pending
branch: alpha/password-all
---
Password bootstrap (D-046, founder 2026-12-06): until an owner enrols an authenticator, a passkey or a phone approval key, typing the password again at home approves every action and confirms every owner change, including the high-risk ones, so the whole feature set works on a password-only box. The level structure stays and applies again to that account as soon as it enrols a factor; one setting (password_bootstrap) turns the policy off. Dashboard, phone and Settings > Permissions say so in plain words. Same limits, lockout and audit as password sign-in.
