<!-- SPDX-License-Identifier: Apache-2.0 -->
# APT 2.0 and other news

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=1gwzfPPbXZA |
| Event and speaker | DebConf19 (from the archive link in the transcript header); speaker introduced as Julian Andres Klode (name garbled in the transcript, UNCERTAIN spelling) |
| Length | 22 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — useful background on APT pinning, locking and the shutdown inhibitor; no change to how we build, but three small things to wire or test |

## The answer first

This is a status report from the APT maintainer, given in 2019. It explains several safety features that are now part of the APT we ship: a "never" pin that switches a package source off for good, a lock that stops two package tools running at once, and a block on rebooting while packages install. For OneMind the most useful step is small: when we add our own package source for kits, pin everything outside our pinned snapshot and our own source so nothing else can ever slip in, and make sure our Go daemon and the update flow respect the same lock and the reboot block.

## What the talk says

- [00:27] The talk covers recent news in APT (the tool that downloads and installs Debian packages) and dpkg (the lower-level tool that unpacks them).
- [00:38] Clean-up in the experimental branch: about 3,400 lines of old C++ interface were removed. This broke the ABI (the binary contract other programs link against), so the speaker fixed every program that depended on it. Hidden header includes were tidied too, which broke some builds unexpectedly.
- [01:37] APT's private copy of triehash (a generator for very fast lookup functions) was removed; the speaker has a separate talk on it.
- [01:57] Work for Ubuntu's paid extended support (ESM) for the "trusty" release: the list of updates is public, but the package files need a login. The first idea was a negative pin (a pin is a priority number that tells APT which source to prefer). That failed: asking for the release by name on the command line still pulled paid updates, and another pin in the same file could override it depending on order.
- [03:17] The fix is a new pin value called "never". It beats every other pin, whatever the order. A source pinned this way is switched off and nothing else can switch it back on.
- [03:47] Idea, not yet tried at the time: unattended-upgrades (the tool that installs security updates on its own) could pin all non-security sources to "never" instead of its slow, risky filtering code.
- [04:55] Locking fixes. The year before, dpkg gained a "frontend lock": a tool like APT holds it for its whole run and tells dpkg it already has it. This closes the gap where a second tool could start dpkg in between steps. Several bugs were fixed, mostly in python-apt: locks never released after downloads, and a lock silently dropped when a cache object was closed. The second bug hurt unattended-upgrades, which opens and closes the cache many times; crashes dropped after the fix.
- [08:42] People rebooted while packages were installing and broke their systems. APT 1.8.1 added a systemd inhibitor (a request to systemd to hold off shutdown) of the "block" kind while it installs. Limit: it works for systemctl and the desktop, but a plain reboot command run as root ignores it. The speaker expects systemd to change so reboot waits.
- [10:33] An apology: when Debian buster was released, APT refused sources whose release details had changed (for example "testing" changing its code name), which surprised users. The aims were to stop a network attacker serving the plain stable source in place of the security source, and to stop pins by code name silently ceasing to apply. The speaker notes the security source was recently renamed to end in "-security" instead of "/updates", so its name no longer matches plain stable. Softer ideas: make a mismatch between the configured name and the served name an error, and warn when a pin by code name does not match how the source is written. Still under discussion.
- [13:31] dpkg news: trigger loops (post-install hooks that keep firing each other and abort an upgrade) are mostly fixed since dpkg 1.19.7 (the speaker was not sure of the exact version). Packages can build without root by setting the Rules-Requires-Root field to "no". start-stop-daemon learned the systemd readiness protocol. dpkg's Perl modules are on CPAN. Cross-compiling got better.
- [14:39] Warning: dpkg's database on disk is private. Tools that read its files directly will break. This blocks a planned feature: recording a full tree of installed files per package, with checksums and extended attributes.
- [15:39] Wish list for APT 2: patterns (search expressions like "all packages with leftover config files"), which would also allow pinning by pattern; started by rebuilding aptitude's syntax.
- [17:21] More wishes: pinning and upgrading by source package, so all binaries built from one source move together; a better dependency solver (the speaker started one and paused it); and making the signed InRelease file mandatory, with open questions about unsigned sources.
- [19:33] Why the last point matters for security: the code that falls back from a signed source to an unsigned one is spread across several places, and the speaker worries a bug there could make APT treat an unsigned source as signed. No decision yet, because the change would break many setups.
- [20:04] Questions: asking APT for "the package that provides this codec or this pkg-config file" (the speaker wants that moved from PackageKit into APT), folding apt-file into APT, and single-line search output (an option exists; see the apt.conf manual).

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Add an APT preferences file that pins any source other than our pinned snapshot and our own kit source to "never" | Adapt | Image build, kits / offline packs | The talk shows "never" is the only pin that cannot be overridden by order or by naming a release. It is a native guard against a stray source. (our note: confirm the exact spelling and behaviour on Debian 13 before relying on it.) |
| Make our Go daemon and CLI call APT (or go through its lock) when installing a kit .deb, never dpkg alone in a loop | Take | Go daemon, kits | The talk explains that the frontend lock only protects tools that take it, and that a second tool slipping in mid-install broke installs. (our note: applying this to our daemon is our own step.) |
| Test that our update and reboot paths respect the block inhibitor; use the systemd-aware reboot path, not a raw reboot | Take | RAUC update flow, dashboard "restart" button | The talk says a plain root reboot ignored the block in 2019. Our writable layer and kits install packages; a reboot mid-install would break them. (our note: check current systemd behaviour on Debian 13.) |
| Never read dpkg's database files directly for SBOM or inventory; use dpkg-query | Take | SBOM, CVE scan gate | The maintainers say the layout is private and will change. |
| Set Rules-Requires-Root: no in our own .deb packages | Take | Our .deb packages | Building without root is safer and simpler in CI. (our note: this later became the default in newer debhelper levels; verify.) |
| Refer to Debian releases by code name ("trixie"), not "stable", in every sources entry and pin | Take — we already do this | Image build | The talk's buster breakage came from suite names changing meaning. Our build pins snapshot sources by code name already. |
| APT patterns for owner-facing commands such as "remove leftover config" | Watch | CLI, maintenance | Wish-list in 2019. (our note: patterns shipped in APT 2.0; worth a look for clean-up tasks.) |

## Debian packages, tools and commands named

- apt — package installer; the subject of the talk; in Debian.
- dpkg — low-level package tool; in Debian.
- python-apt — Python bindings for APT; in Debian (implied, as part of the APT family).
- unattended-upgrades — automatic security updates; discussed as an existing Debian/Ubuntu tool.
- triehash — perfect hash function generator; APT's private copy was removed.
- aptdaemon — background package service in Ubuntu (heard as "app daemon").
- aptitude — alternative package front end; source of the pattern syntax.
- Xapian — search index library that some aptitude patterns need.
- systemd inhibitors, systemctl — the shutdown-block mechanism APT 1.8.1 uses.
- start-stop-daemon — part of dpkg; now speaks the systemd readiness protocol.
- PackageKit, AppStream — mentioned in questions as where "what provides this" lives today.
- apt-file — searches the archive for a file; asked to become part of apt.
- apt.conf, the preferences file, sources.list, InRelease — APT configuration and metadata files named.

## Open questions and things to verify

- The talk is from 2019. Most wish-list items have moved since; check what Debian 13's APT actually does for patterns, the solver and mandatory InRelease (our note).
- Whether a raw reboot now waits for block inhibitors on Debian 13 was only "planned" in the talk.
- The dpkg version that fixed trigger loops (1.19.7) was stated with "I think" — UNCERTAIN.
- The pin value in the unchanged-suite example was heard as a three-digit number that is unclear in the transcript — UNCERTAIN.
- The speaker's solver project name is garbled in the transcript — UNCERTAIN, not reproduced here.
- The idea of unattended-upgrades using "never" pins was untested at the time; we do not know from the talk whether it was adopted.

## One line from the talk

"If you break it, you have to fix it, right?"
