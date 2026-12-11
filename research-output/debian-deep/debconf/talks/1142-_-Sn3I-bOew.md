<!-- SPDX-License-Identifier: Apache-2.0 -->
# Software bundling sucks: Why we should embrace it anyway

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=_-Sn3I-bOew |
| Event and speaker | DebConf16 (from the archive link in the transcript header); speaker introduced as Matthias (surname not stated in the talk) |
| Length | 39 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — clear map of the "bundle" formats (AppImage, Snap, Flatpak, Limba) and their security trade-offs; useful for our Market and kit design, but the 2016 details are old |

## The answer first
The talk explains why software makers ship "bundles" (an app plus everything it needs) instead of .deb files, and what that costs in security fixes, disk space and look-and-feel. For OneMind it is background for deciding how Market apps and add-on kits are packaged and who patches the parts inside them.

## What the talk says
- [00:23] A bundle is an app that carries its own libraries, even basics like libc and GUI toolkits, so it runs on many Linux systems without rebuilding. Unlike a container it does not carry a whole distribution, and it targets desktop apps more than servers.
- [01:37] The root conflict: app authors want users on the newest release at once. A distribution wants stability, policy fit and its own backported fixes. These goals pull apart.
- [05:45] Why makers avoid .deb and .rpm: install scripts run as root, a stray package can break distribution upgrades, formats differ per distribution, and the formats are heavy for just shipping an app.
- [08:36] Why bundling is risky: the app author must now patch every bundled part (for example OpenSSL), copies waste disk space, the quality and licence checks Debian does would fall on upstream, and bundled GUI toolkits can look and behave differently from the rest of the desktop.
- [11:08] Bundling will happen whatever Debian says, because makers (including commercial ones) gain too much from it. It also answers a real Linux problem: you can rely on almost nothing but the kernel.
- [14:05] AppImage is a single downloadable executable with no integration needed. Snap uses squashfs images with a background service and a store, and sandboxes with kernel features. Flatpak splits the app from a shared "runtime" (a kernel-less base system), uses OSTree (heard as "OSG", UNCERTAIN) for deduplication and has what he calls probably the most advanced desktop sandbox, where the desktop opens the chosen file and hands it to the app. Limba, the speaker's own project, splits everything into small bundles with declared dependencies; he has parked it as research.
- [27:10] No single format can fit all needs, because the design choices (home directory vs system, split runtime or not) conflict.
- [28:12] The speaker's advice for Debian: allow bundling, publish best practices (such as hardening flags), extend Lintian to check bundles, maybe host a trusted bundle repository, and build a trust path to it. The questions admit that runtimes can lose security support after a short time [36:40].
- [38:18] Limba runs no scripts at install time and has some sandboxing, so it avoids the root-script risk of .deb files. NixOS (many versions of a package side by side) is named as the closest idea, but he doubts Debian would adopt it.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| For Market apps, prefer images whose base we rebuild and scan ourselves, so one place patches shared parts | Adapt | k3s Market, CVE scan gate | The talk's main fear is nobody patching bundled libraries (the action itself is our note) |
| Require each signed kit to list what it bundles (SBOM) and who updates it | Adapt | Kits, SBOM per image | Makes the "who patches OpenSSL" question answerable (our note) |
| Do not add Flatpak, Snap or AppImage to the base image | Not for us | Read-only root, RAUC image | Adds a second update system beside RAUC and TUF (our note) |
| Watch Flatpak only if the desktop ever needs third-party GUI apps | Watch | Wayland desktop, kiosk | Its sandbox design is the strongest here (our note: Flatpak is in Debian) |

## Debian packages, tools and commands named
- flatpak (formerly xdg-app), ostree
- snapd (Snappy), squashfs
- appimage (AppImageKit), limba (the speaker's project)
- lintian (suggested to check bundles)
- Docker, rkt (Rocket), Chef omnibus packaging, Sandstorm, NixOS (named only for comparison)
- cgroups (kernel feature used for sandboxing)

## One line from the talk
"Bundling will pretty much always happen."
