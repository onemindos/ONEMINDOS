<!-- Rules: docs/leap/AGENT-QUEUE.md. One issue per PR, under about 600 changed lines. -->
<!-- Write "Refs #n", never "Closes #n": issues are closed by hand once the work is truly done. -->
Refs #

## Why

## What

## Debian
<!-- What does Debian do here, what do we write, and if we write our own code, why does nothing in Debian fit? "No part in this" is a valid answer. -->

## Tests
<!-- The exact commands you ran and their result. -->

## Not done

## Checklist
- [ ] Real data through the gateway; no mock or placeholder data on a screen a user can reach
- [ ] Reachable from a route, a dashboard screen or the `onemind` CLI
- [ ] A test that fails without this change; touched suites pass
- [ ] `make lint`, `scripts/changes.py check`, `scripts/hygiene.py`, gitleaks pass
- [ ] `changes/<branch>.md` fragment added; CHANGELOG.md and STATUS.md untouched
- [ ] Every commit signed off (`git commit -s`)
- [ ] Touches sign-in or the box screen (greetd, auto-login, desktop session/autostart, `onemind-desktop` launchers, kiosk, swaylock/PAM/`screenlock`, unlock or auth endpoints)? Written security review ("what can a person at the screen, or on the LAN, do before signing in?") and R530 VM boot-lock check in this PR; Latitude KVM locked-at-boot check before release
- [ ] No locked decision broken (D-001 to D-031); AI never actuates without human approval
