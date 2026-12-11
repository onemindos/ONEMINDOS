<!-- SPDX-License-Identifier: Apache-2.0 -->
# Chiselled containers

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=R8Xy3xSYWiU |
| Event and speaker | DebConf23 (from the archive link in the transcript header); presented by Pushkar Kulkarni, with Vladimir Petko joining online (named by the session host) |
| Length | 20 minutes |
| Area | cont |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a good idea (cut packages into slices to shrink images) but the tool was Ubuntu-only and unreleased; worth knowing for Market app images |

## The answer first
Chisel builds very small container images by installing only the needed parts ("slices") of Debian-style packages, with no shell and no package manager. It keeps a record of which package versions went in, so it is "distroless with provenance". At the time it only worked with Ubuntu archives, so it is a watch item for us, mainly for container images in the Market.

## What the talk says
- [01:15] A "slice" is a named group of files from one package, for example a config slice and a libs slice of the C library. Slices are written in YAML, and shared definitions live in a "chisel-releases" repository ([02:46]).
- [03:15] Slices can depend on other slices, inside the same package or in other packages. The name format is package name, underscore, slice name. The Java 8 headless runtime example is split into core, locale, security, AWT and management slices (plus a JFR slice).
- [05:45] Demo: normal Java 8 and 11 images are about 321 MB and 440 MB ([06:12]). A chiselled Java 8 image came out at 105 MB ([08:46]), and keeping only the core slice gave 92.2 MB ([10:17]).
- [10:52] The command "chisel cut" takes a release (which distribution and slice database to use; the demo used Ubuntu 22.04), a target root folder, and a list of slices. The tool was not yet released as a binary, so the demo built it from source (it is written in Go; [12:08]).
- [12:28] Debian maintainer scripts are not supported. Small Starlark "mutate" scripts replace them where needed.
- [13:39] Benefits claimed: smaller images, less to update, a smaller attack surface, CVE updates only for the packages you have. "Distroless" (an idea from Google) means no package manager and no shell.
- [15:04] The extra point is provenance: images are built from a known distribution's packages, so you can show what versions went in. Limits: Ubuntu archives only for now (a Debian pull request was open), release and cache validation with GPG signatures still being worked on, amd64 and arm64 only ([15:51]).
- [16:38] The biggest cost is writing slice definitions: someone must understand each package well enough to turn package dependencies into file-level dependencies. Helper tools exist (a package tracker by Vladimir, a tool listing dynamic dependencies). For Java 9 and up, jlink can shrink the runtime further ([17:41]).
- [18:10] Conclusion: production containers should be small, self-contained and appliance-like, doing one thing; chiselled images aim to give both the small size of distroless and the package ecosystem of a distribution.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep Market app images minimal and built from pinned Debian packages, with an SBOM per image | Adapt | k3s apps, SBOM, Trivy gate | Same goals as the talk: fewer packages, fewer CVEs, known provenance; the SBOM and Trivy link is our note |
| Watch Chisel's Debian support before using it | Watch | Market kits and one-step image installs | Ubuntu-only and unreleased when given; Debian 13 support unknown (our note) |
| Do not slice the host OS image with Chisel | Not for us | Base image | Our host is built with pinned snapshot packages and needs the normal package tools for updates (our note) |

## Debian packages, tools and commands named
- chisel (and "chisel cut"), chisel-releases (slice database)
- libc6, openjdk-8-jre-headless (slice examples), base-passwd (mutate example, UNCERTAIN spelling in transcript)
- Docker, a Go build container
- Starlark (mutation scripts), YAML slice files
- jlink (Java runtime trimming)
- GPG signature checks of the archive
- Google distroless images (for comparison)

## One line from the talk
"We call it distro-less, but with provenance." [15:45] (the transcript writes "providence", a speech-to-text slip)
