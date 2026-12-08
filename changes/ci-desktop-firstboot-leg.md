---
pr: pending
branch: ci/desktop-firstboot-leg
---
CI now runs the PC desktop first-boot check (F36, F44, F67, F68: greetd starts the OneMind desktop on the box's display, with a screenshot) on every full image run, as its own job. Before, no workflow passed FDESKTOP=1, so the release that showed a sign-in prompt on every PC (live bug #1849) passed CI.
