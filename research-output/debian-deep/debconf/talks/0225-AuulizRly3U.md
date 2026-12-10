<!-- SPDX-License-Identifier: Apache-2.0 -->
# How do Rust packages get into Debian ?

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=AuulizRly3U |
| Event and speaker | The transcript header's archive link points to MiniDebConf Berlin 2024. The speaker gives only his first name, Matthias, and says he contributes to the Debian Rust team. |
| Length | 24 minutes |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — good background on why Rust software in Debian is safe to install but hard to backport; it changes little in what we build |

## The answer first

Rust programs in Debian are built fully offline from Debian's own packaged copies of every library, so a Rust tool installed from Debian is as trustworthy as any other Debian package. The cost is that newer Rust software is hard to bring back to a stable release, because dozens of libraries must match. For OneMind: take Rust tools from Debian 13 as they are, and run `cargo debstatus` before ever promising to package a Rust program ourselves.

## What the talk says

- [00:56] Rust basics: `rustc` is the compiler, Cargo is both the build tool and the package manager (like pip for Python), and "crates" are libraries. The standard library is small, so almost any program needs several crates, fetched from the central registry crates.io.
- [01:56] debcargo is Debian's own tool, written in Rust. It works out dependencies and optional features and produces a ready Debian source directory for a crate.
- [02:21] Rust is already hard to avoid: command line tools (bat, exa, ripgrep), desktop programs, and libraries such as Python's cryptography module and librsvg (the SVG drawing library GNOME uses).
- [03:14] The Rust team maintains the compiler, Cargo, debcargo and rustup (installs upstream toolchains for developers). All crates live in one big shared repository, one folder per crate. Updating one crate often forces updating ten or even fifty others.
- [04:21] `cargo debstatus` run on a project shows, in colour, which of its dependencies are already in Debian, which are missing and which are outdated. It is the way to estimate the work before starting.
- [05:21] Packaging a crate is mostly automated: two scripts call debcargo, then you build with sbuild (Debian's clean-room build tool). Manual work is the copyright file, sometimes removing features, adjusting rules or tests. Several crates a day is realistic.
- [06:22] Rust "features" are optional parts of a crate switched on at build time. Debian models each feature as a virtual package (a name that one real package "provides"), so there is one binary package per crate, not one per feature.
- [07:30] gtk-rs is the set of Rust bindings to the GTK libraries (written in C): a low-level crate that makes direct, "unsafe" calls and a high-level one on top. Most Rust desktop apps use GTK 4 and libadwaita.
- [08:19] For an application (including one not on crates.io), the dependencies in its `Cargo.toml` file are translated by hand into Debian build dependencies on the library packages with the right features. The team is working on automating this.
- [09:44] The rules file sets some flags, uses a Debian wrapper script for Cargo, and links the system-installed crates into a local Cargo home. debhelper then builds with no internet access, only from Debian packages.
- [10:45] Why bother: native packages for many CPU types, no need for Flatpak, smaller size, reproducible builds, and apps that also adapt to phone screens. Examples: a travel lookup app, and the new GNOME camera app and image viewer written in Rust. The image viewer uses image loaders in the background to do the rendering and only shows the result.
- [12:52] Work in progress: video offloading. A GStreamer plugin written in Rust lets GTK pass video frames straight to the graphics hardware (through DMA-BUF, a way to share memory buffers between drivers), so playback uses almost no CPU.
- [14:57] Questions. One repository for everything was chosen to save effort (about 2,000 crate source packages) and makes chain updates easier. Backports are hard: the compiler is laborious to backport and every crate version must match; there is no team policy yet. At 19:38 an audience member notes the security team already backports newer Rust toolchains to stable for Firefox and Chromium.
- [18:28] When two programs want different versions of one crate, the team normally patches them to use the same one; for small version steps this works about 80% of the time, he says. Two versions side by side are kept only for major version jumps and are discouraged, because supporting duplicates with security fixes is very costly.
- [22:35] Why depend on binary library packages that only contain source code? Because of the feature virtual packages: if upstream drops a feature, the build fails at once and the maintainer notices.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Install Rust-written tools from Debian 13 packages, never with `cargo install` or a download script | Take | Image package list | The talk shows Debian builds them offline, only from Debian's own packages. (our note) That fits Debian-native-first and our pinned, reproducible image. |
| Before agreeing to package any Rust program ourselves, run `cargo debstatus` on it and count the missing crates | Take | Our own `.deb` packages, Market kits | It turns "how hard is this" into a number in minutes. Many missing crates means: ship it as a container app instead. (our note) |
| If we must ship a Rust program Debian lacks, build it in our own pipeline with vendored crates (copies kept with the source) and a lock file, and list every crate in the SBOM | Adapt | Our `.deb` builds, SBOM and CVE gate | We cannot upload 50 crates to Debian on our schedule. Vendoring keeps the build offline and repeatable, but then we own the security updates. (our note) |
| Do not plan on backporting newer Rust-based software onto Debian 13 | Take | Kernel and graphics stack planning (Mesa, GNOME parts) | The talk and its audience agree this is painful: compiler plus dozens of matching crates. Prefer what trixie ships, or a container. |
| Follow GTK video offloading for our Wayland kiosk and low-power boards | Watch | Desktop, kiosk mode, arm64 boards | Near-zero CPU video playback matters on small boards. It was unfinished at the time of the talk. |
| Joining the Debian Rust team's shared repository or its feature-package scheme | Not for us | none | That is Debian's internal method for the whole archive; our own code on the box is Go and Python. (our note) |

## Debian packages, tools and commands named

- rustc — the Rust compiler — in Debian, maintained by the Rust team.
- cargo — Rust build tool and package manager — in Debian.
- debcargo — turns a crate into a Debian source package — in Debian.
- rustup — installer for upstream Rust toolchains — maintained by the team per the talk.
- cargo-debstatus (`cargo debstatus`) — shows which dependencies are already in Debian — presented as the team's tool; packaging status not stated.
- sbuild — clean-room package builder — in Debian.
- debhelper — standard Debian build helper — in Debian.
- crates.io — central Rust library registry — outside Debian.
- bat, exa, ripgrep — command line tools written in Rust — named as examples of packaged software.
- python-cryptography — Python library with Rust inside — named as an example.
- librsvg — SVG rendering library used by GNOME — named as an example.
- gtk-rs, GTK 4, libadwaita — desktop toolkit and its Rust bindings — packaged per the talk.
- GStreamer GTK plugin (written in Rust) — video output for GTK apps — work in progress at the time.
- Railway (travel information app), GNOME camera app and image viewer — Rust GTK apps said to be in Debian; exact package names not given.
- Mesa, Firefox, Chromium — named in questions as software that needs a recent Rust compiler.
- Flatpak — named as the alternative the team wants to make unnecessary.

## Open questions and things to verify

- The talk predates Debian 13. Check which Rust compiler version trixie ships and whether a crate backport policy now exists. (our note)
- The automation for turning `Cargo.toml` dependencies into Debian build dependencies was still in progress at the time. Its state today is unknown.
- The speaker says video is usually drawn through OpenGL and so happens on the CPU; that wording is loose and may be a transcript or speaking slip. UNCERTAIN.
- Names of the GNOME camera app and image viewer, and of the image-loader library, are not said in the talk.
- "About 2,000" crate source packages is the speaker's rough figure at the time.
- Our desktop client app uses Rust through its app framework. It is built outside the OS image, so Debian's crate rules do not bind it, but its crates still belong in our licence and CVE tracking. Verify that they are covered. (our note)

## One line from the talk

"It's fully offline, no internet access."
