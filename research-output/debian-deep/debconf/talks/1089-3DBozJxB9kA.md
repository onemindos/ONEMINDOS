<!-- SPDX-License-Identifier: Apache-2.0 -->
# A Debian maintainer's guide to Flatpak

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=3DBozJxB9kA |
| Event and speaker | DebConf17 (2017, from the archive path; the speaker also calls it DebConf 17). Speaker introduces himself as Simon, from an open source consultancy (heard as "Calavera", likely Collabora, UNCERTAIN), working with Valve on Steam and SteamOS |
| Length | 55 |
| Area | cont |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 4 — explains the Flatpak model we already ship for desktop apps, and shows how to build Flatpak runtimes from Debian packages |

## The answer first
Flatpak is a way to run desktop apps in a sandbox, on top of a shared "runtime" (a small, separate set of libraries). Debian is good at building those runtimes. OneMind already ships Flatpak on the desktop image as a way to add desktop apps to a read-only box. The most useful thing to take: build our own small Debian-based runtimes (or use Debian's packaged ones), and treat each app's permission list and portals as part of the human-approval story.

## What the talk says
- [00:37] Flatpak (formerly xdg-app) is a sandboxed framework for desktop "leaf" apps, the kind found in an app store, not libraries other things depend on. It is Linux-only and works on any distribution.
- [02:24] Shipping one binary for "generic Linux" is hard. Vendors pick an old baseline and bundle the rest, then often forget to update the bundled libraries. The LSB (Linux Standard Base) tried to fix this and barely got used.
- [05:13] Debian has the reverse problem: some fast-moving apps age out within a two-year stable release. Backports only partly help, and backporting a big library like GTK can break whole desktops.
- [07:23] Flatpak's answer is the runtime: a private copy of /usr (merged-/usr style) that the app sees instead of the real system. It needs no compiler, package manager or init. Anyone can build one. A matching SDK runtime holds the build tools.
- [09:06] Reference runtimes: the Freedesktop platform (built from a Yocto base), the GNOME platform, KDE and Fedora runtimes; a Debian-based one was coming. Valve was interested in a Steam-like runtime.
- [11:43] Demo: installing a Minetest-style game from Flathub (the central Flatpak app store). The Freedesktop runtime was around 160 MB. Inside the sandbox the app sees /usr from the runtime, its own files in /app, and an almost empty home folder.
- [16:48] Runtimes have branches (for example GNOME 3.24, then 3.26). An app moves to a new branch at its own pace. [47:03] A branch is not a fixed version: point releases of the same branch carry bug and security fixes.
- [18:06] Not every library goes in a runtime. Apps bundle uncommon libraries, or ones they develop in lockstep with, under /app. Apps do not need to be relocatable; they are always built for /app.
- [20:19] Deployment uses OSTree, a Git-like store for operating system files with hashed, deduplicated objects. Flathub is a "remote" you pull branches from.
- [21:07] Sandboxing uses Linux namespaces (private views of mounts, processes, network). Unprivileged user namespaces carry kernel-bug risk, so Debian's kernel turned them off by default behind a runtime sysctl. Flatpak therefore uses bubblewrap, a tiny setuid helper with a reduced feature set that always sets "no new privileges".
- [26:18] Each app has a permission list, like Android permissions (network, sound, Wayland or X11 socket, GPU device). Portals let an app reach outside the sandbox only with the user's consent, for example a file chooser that runs outside the app and passes only the chosen file in.
- [28:38] Key insight: you modify libraries, not apps. Recent GLib and GTK use portals automatically when inside a sandbox. Portals talk over a filtered D-Bus; xdg-desktop-portal hands work to a per-desktop backend.
- [29:55] Flatpak does not replace Debian. System services, the desktop shell, command-line tools and servers stay out of scope. Debian adds value as a runtime builder and for well-maintained apps; for neglected apps an upstream Flatpak may serve users better.
- [34:36] Prototype "flat-deb": debootstrap a minimal Debian, install chosen packages, strip init and even dpkg, and publish as a runtime; apps are described in YAML. A build profile (heard as "package.flatpak.app") rebuilds a package with prefix /app. Demo: Debian's patched OpenArena on a small Debian games runtime.
- [40:12] Q&A: Tor Browser would fit Flatpak well; extra runtimes cost disk, reduced when reproducible builds let OSTree deduplicate files; Flathub tags non-free apps so a store can hide them.
- [47:52] Version pinning: the flat-deb prototype takes whatever apt offers when the base is built and has no way to lock one exact package version yet. The expected practice is to name a Debian suite and rebuild the app regularly.
- [49:10] Security updates: a runtime that Debian builds must be rebuilt by Debian when a library is fixed (ideally automatic). A runtime from GNOME or Flathub is that source's job, and a user who trusts it trusts its update process, not Debian's.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep Flatpak (Debian package `flatpak`) as the add-on path for desktop apps on the read-only root | Take — we already do this (Flatpak installation config and a per-user Flatpak area exist in the image layers) | Wayland desktop, Market | Fits the read-only, A/B image: apps live outside the root and update on their own |
| Ship `xdg-desktop-portal` plus a backend matching our Wayland desktop, and test the file-chooser portal (our note: it is not listed by name in our package list; check it is pulled in) | Take | Desktop, kiosk | Portals are how a sandboxed app gets one file with the user's say-so; matches our "human approves" rule |
| Show each Flatpak app's permission list on the Market screen before install, and default to no home-folder access | Adapt | Market, capability gateway | Same idea as our approval gate, applied to desktop apps |
| Build a small OneMind runtime from pinned snapshot.debian.org packages (flat-deb idea) instead of trusting a big third-party runtime | Watch (our note: check what replaced flat-deb today) | Image build, kits | The talk shows a Debian-built runtime is much smaller and Debian rebuilds it for fixes; pinning and the CVE gate are our note, since the prototype could not pin exact versions |
| Decide policy for Flathub: off by default, or on with non-free hidden | Adapt | Market, licence tracking | The talk says Flathub tags non-free apps; our DFSG/AGPL tracking should read those tags |
| Leave unprivileged user namespaces as Debian ships them and rely on bubblewrap (our note: Debian 13 behaviour should be checked) | Watch | Kernel, AppArmor | The talk's security point still matters for any box running untrusted apps |
| Do not use Flatpak for services or command-line tools | Not for us | k3s apps, daemon | The talk itself says servers belong in containers; we already use k3s for that |

## Debian packages, tools and commands named
- flatpak — sandboxed desktop app framework — packaged in Debian; the speaker maintains related packages.
- xdg-desktop-portal — the portal service with per-desktop backends — speaker says he maintains it in Debian.
- bubblewrap — small setuid sandbox helper used by Flatpak — talk does not say whether it is in Debian (our note: it is).
- ostree — Git-like storage for OS files used to ship runtimes — talk does not say.
- flatpak-builder — builds apps from a JSON manifest — talk does not say.
- flat-deb — the speaker's prototype that builds runtimes from Debian packages — not in Debian (prototype).
- debootstrap — makes a minimal Debian tree — Debian tool.
- debhelper, build profiles — Debian packaging helper and its per-build options — Debian tools.
- dbus-daemon — message bus; the speaker was adding sandbox filtering to it — in Debian.
- GNOME Software — graphical app store front end — talk does not say.
- Flathub — central Flatpak app repository — not Debian.
- Yocto, LSB, Snap, AppImage — other build systems and app formats, mentioned for comparison.

## Open questions and things to verify
- The talk is from 2017. Flatpak, Flathub, portals and the Freedesktop runtime have changed a lot since; the sizes and versions given are from then.
- What happened to flat-deb and the "Debian games runtime"? Not stated here; check before relying on it.
- The build profile name was heard as "package.flatpak.app" (UNCERTAIN spelling).
- Debian's user-namespace default has changed since 2017 (our note: verify what Debian 13 ships and whether our AppArmor policy affects bubblewrap).
- The dbus-daemon filtering work mentioned may have landed in some form; not covered here.
- Whether kernel page cache shares identical library files across runtimes: the speaker guessed yes but had not checked.
- (our note) Malcontent (parental controls for Flatpak) is listed in our master plan; check how it interacts with the per-app permission screen we want.
- (our note) Decide whether Flatpak runtimes count toward our per-image SBOM and Trivy gate, or get their own scan, since they update outside RAUC.
- (our note) Offline packs: confirm Flatpak's offline install path (bundles or a local OSTree mirror, as the demo used) works on a box with no internet.
- The demo turned off GPG checking for a local mirror; in our setup signature checks must stay on (our note).

## One line from the talk
"Flatpak runtimes are Flatpak's answer to this."
