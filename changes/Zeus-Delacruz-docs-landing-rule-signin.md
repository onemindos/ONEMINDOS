---
pr: pending
branch: Zeus-Delacruz/docs-landing-rule-signin
---
Landing rule for sign-in and box-screen changes (founder, 2026-12-13, after the box-screen bypass): a PR touching greetd, auto-login, the desktop session or autostart, the onemind-desktop launchers, the kiosk, the screen lock or the unlock and auth endpoints needs a written pre-sign-in security review and an R530 VM boot-lock check before merge, and a locked-at-boot check on the Latitude over KVM before release. Added to AGENTS.md, CLAUDE.md and the PR template.
