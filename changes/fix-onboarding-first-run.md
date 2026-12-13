---
pr: pending
branch: fix/onboarding-first-run
---
First-run fixes from the onboarding pass in the x86 lab (2026-12-08). A box nobody owns yet now opens on "Set up this box" by itself, where before it showed a sign-in form and hid setup behind "Other ways to sign in". Signing in with the name typed at setup works: "Bea Example" is sent as the username made from it (bea-example), so the owner is no longer refused on the box's own screen after a restart. The sign-in refusal is shown next to the form, above the other ways to sign in.
