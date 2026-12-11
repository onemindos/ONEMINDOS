<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian Edu - Upgrading a preconfigured CDD

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=LRPu3GwiISs |
| Event and speaker | DebConf5 (2005), per the archive link in the transcript header; speaker Petter Reinholdtsen, introduced by the session chair (name spelling from speech-to-text, UNCERTAIN) |
| Length | 46 min |
| Area | update |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — the config layering rule (defaults, site, host, fixed overrides) is still the right way to ship config on a read-only image |

## The answer first
A Debian Edu developer (a school-focused custom Debian, called a CDD, "custom Debian distribution") explains why upgrades are not truly seamless when you customise packages. His fix is simple: packages should read config from several layers, so site changes never collide with package defaults. This is the same idea as our read-only root plus an overrides layer.

## What the talk says
- [02:09] A "seamless" upgrade means: install, configure, upgrade, with no questions asked and everything still working. With 2,000 machines, nobody can answer prompts about keeping the old or new config file.
- [03:10] Test case: installing one TeX viewer broke on upgrade because a dependency changed its own config file; in non-interactive mode the install simply failed. His test: could you fix it by phone for your grandmother?
- [05:20] User settings break too: a desktop upgrade moved the logout button and broke most panel launchers because they pointed at files that had been renamed. Mixed versions across machines are worse, since desktops upgrade settings but cannot downgrade them.
- [08:10] Server config: they need a few lines in the Squid proxy config, but editing a file under /etc makes dpkg ask keep-old-or-new on every upgrade. He sees this as a merge problem between two branches.
- [10:51] Fix one: a hidden debconf question (a setting that is never shown to a normal user, only preseeded by custom distros). The config script must read the existing config file first, because debconf values cannot be trusted between runs; the post-install script writes the file only if the values differ.
- [14:38] Fix two: never change config file format between versions, and read several layers: package defaults, site-wide, host, user, plus "fixed" override files at each level so an admin can force a value.
- [24:13] Q&A: Apache's order-sensitive config is the bad example; ".d" directories help. Multi-level reading suits a shared library; KDE already does this with a path list. About 20 of roughly 1,000 packages in his distro need such work.
- [34:24] He says that for four or five packages he got upstream authors to change how the program reads config, just by explaining the problem. Debian has over 10,000 applications, so every maintainer would need to raise it with their own upstream.
- [30:54] Q&A: config-management tools (cfengine) overwrite files and break upgrades. A Spanish workaround swaps the original file back just before each upgrade. Another team's answer is "wipe and reinstall".

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Ship our config as layers: defaults in /usr, our overrides in drop-in ".d" files, owner choices in /etc or /var | Adapt | Read-only root, Go daemon, gateway config | Updates by RAUC replace the root whole, so owner config must live apart from defaults (our note on the RAUC link) |
| Use debconf preseeding or drop-ins instead of editing package files in the image build (the build tooling link is our note) | Adapt | mmdebstrap image build, own .deb packages | Avoids the keep-old-or-new prompt and keeps builds unattended |
| Write a "can an owner fix this by phone" check for update failures (our note) | Watch | A/B update, health check and rollback | Matches our rule that a failed update rolls back without owner action |

## Debian packages, tools and commands named
- debconf (hidden questions, preseeding), dpkg conffile handling
- squid, apache2, kde, popularity-contest (shell example of layered config)
- FAI (fully automatic installation) and cfengine, mentioned in questions
- debian-installer preseeding
- ".d" config directories

## One line from the talk
"try to explain to your grandmother over the phone"
