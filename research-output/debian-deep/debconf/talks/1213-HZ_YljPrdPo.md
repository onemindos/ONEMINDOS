<!-- SPDX-License-Identifier: Apache-2.0 -->
# Packaging the free software web for the end user

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=HZ_YljPrdPo |
| Event and speaker | DebConf15 (the speaker refers to it); speaker name not stated in the talk (he maintains Redmine in Debian and mentions Brazil) |
| Length | 43 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — the same problem as our Market (one-step apps for non-technical people), solved on plain Debian packages; the design ideas carry over |

## The answer first
The speaker shows "Shack" (self-hosting application kit): a tool that turns Debian's already packaged web apps into one-click installs, with a command line and a web screen. It is an early alpha from 2015, so do not copy the code. The design is worth reading: a user-level "application" on top of packages, user data kept apart from install logic, and an approval step before changes apply.

## What the talk says
- [01:20] Goal: a less centralised web. Running your own server is hard for non-technical people, so they end up on big central services.
- [02:46] Debian already holds a lot: over 3,500 packages mention web, and 92 ship Apache config files. But there is no standard for how a web app should be packaged, and configuration that spans packages, databases, DNS, email and certificates are all hard problems.
- [09:04] Aim: let anyone run their own Debian server in a repeatable, secure, upgradable way, reusing the packages maintainers already built. Rivals named: Sandstorm, "Why you no host" (UNCERTAIN name), Bitnami. He says they reinvent packaging.
- [11:34] Design: an "application" is one layer above packages (an email server means several packages set up to work together). A "cookbook" (Chef term) is the install-and-configure recipe. The user's choices (site name, domain) are kept as separate data, so they can be backed up ([14:54]).
- [13:05] Packages should handle their own upgrades; dbconfig-common (helper for app databases) was revived and recommended. Nice to have: several independent instances of one app on the same code (a student wrote an ownCloud patch for this, due in the next upstream version).
- [17:00] Architecture: command line and web screen both write a settings repository. A separate process applies changes, so the web part is privilege-separated. An admin can review and approve changes before they apply.
- [18:22] Status: alpha. Install and update work; removal did not yet (test on a throwaway machine). Apps: static site, WordPress, ownCloud, email. Self-signed certificates for now. The live demo partly failed.
- [26:05] Next: upload to Debian, use socket activation for the web part, ready-made images for cheap hardware (talk to FreedomBox), and an update of the web application policy.
- [36:55] Q&A: Ruby gem version rules are often stricter than needed, so he relaxes them when packaging Redmine.
- [38:12] Q&A: asked about building Debian packages that run the cookbooks, he said no. Debian packages should be good enough alone, and tooling outside the standard would create "non-Debian". He also noted the existing web app policy is outdated and mostly ignored ([38:42]).
- [40:34] Q&A: Shack itself is to be a normal Debian package; in a stable release the configuration code is kept working for that release's app versions, so users get an upgrade path.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep user choices (domain, options) as data separate from install logic | Adapt | Market kits, k3s apps | Talk keeps this data apart so it can be backed up (our note: fits restic) |
| Keep an approval step between "request change" and "apply change" | Take | Capability gateway | Talk lets an admin review changes before they apply (our note: matches our rule that AI never acts without human approval) |
| Do not adopt Shack or Chef | Not for us | n/a | Alpha, Ruby and Chef, and the speaker is unhappy with Chef's speed (our note: we use k3s and our own gateway) |
| Lean on dbconfig-common style handling only for apt-installed services | Watch | Our own .deb packages | Our apps run in k3s, so it applies to few cases (our note) |

## Debian packages, tools and commands named
- dbconfig-common, apache2, nginx
- Redmine, ownCloud, WordPress, GitLab (packaging in progress then)
- gem2deb, chef (configuration management), rsync
- Debian web apps policy, wiki upstream guide
- FreedomBox, Sandstorm, Bitnami (other projects)

## One line from the talk
"So if people can't control the server side, then they are being controlled."
