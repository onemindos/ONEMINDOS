<!-- SPDX-License-Identifier: Apache-2.0 -->
# AppStream: Machine-readable metadata for all the things!

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=J5v4dWgwrP4 |
| Event and speaker | A speaker introduced only as Matthias (first name); the archive link in the transcript header points to DebConf16 (2016) |
| Length | 21 min |
| Area | desk |
| Transcript source | local speech-to-text (errors in names and terms are possible; the captions often write "upstream" where AppStream is meant) |
| Worth for OneMind | 2 — a ready-made, Debian-native format for describing apps (name, icon, licence, device support) that could shape our Market kit descriptions |

## The answer first
AppStream is a small standard file that describes a piece of software in a machine-readable way: name, summary, icon, licence, which file types it opens. Debian already builds and ships it for software centres. OneMind can reuse the format for Market kits instead of inventing its own description file.

## What the talk says
- [00:56] AppStream is a metadata format. Projects ship a small XML file (usually under a "metainfo" folder). Distributions then merge all of these into one big catalogue, plus icons, for software centres.
- [01:51] Software is split into component types such as generic, desktop application, firmware, font, codec, input method and add-on. Each has a unique ID that works across distributions, like a package name that is not tied to one distro (this also helps check security issues by name).
- [03:26] The file holds name, summary, description, URLs, screenshots, keywords, supported file types and translations. Upstream does the translating, so Debian does not have to.
- [07:11] In Debian a "generator" builds the catalogue from packages and the archive publishes it. It is shipped in a YAML form because the archive team disliked XML. The first generator was slow and Debian-only, so it was rewritten in the D language as a distribution-neutral tool that reads .deb files directly.
- [05:54] Users of the data: GNOME Software, Plasma Discover, Flatpak and Limba (bundle formats), and fwupd (a service that installs device firmware). A tool (name misheard, probably Isenkram, UNCERTAIN) suggests packages when new hardware is plugged in. Ubuntu was moved onto the same generator.
- [10:15] Coverage is still poor: many errors and warnings on the status pages, mostly old metadata or missing icons. Growth in valid data is slow.
- [11:55] Ideas: list provided libraries and Python modules, fonts, and a way to replace bad screenshots. A controversial one is to list non-free firmware in main so the system can offer to enable it, which makes a visible link to non-free.
- [17:50] Licences are included as machine-readable SPDX tags (recommended, not mandatory), but only at whole-project level, so they cannot replace Debian's per-file copyright file.
- [19:51] Metadata files can be checked with appstreamcli validate (or appstream-util validate). Missing or wrong icons cause most archive errors, and no easy tool checks a single .deb before upload; the speaker agrees one would be useful. Errors are to be shown on tracker.debian.org ([14:01]).
- [12:33] Ideas still to be evaluated: filling in provided libraries and Python modules so tools like pip could prefer the Debian package, and listing all binaries to replace command-not-found data.

## What OneMind should do with it
| Action | Verdict | Which part of our OS | Why |
|---|---|---|---|
| Describe each Market kit with an AppStream-style metainfo file (ID, summary, icon, SPDX licence) | Adapt | Market kits, signed add-ons, licence tracking | A standard format with a validator; saves designing our own (our note: add our own fields for capabilities) |
| Use the SPDX licence tag in kit metadata and flag AGPL from it | Take | Licence tracking, CVE and SBOM gates | The format already carries SPDX tags (our note: flagging AGPL from them is our own rule) |
| Offer to enable non-free firmware when a device needs it, via a clear prompt | Watch | Hardware, firmware, installer | Same idea as the talk; fwupd (our note: Debian ships it) may handle device firmware updates |

## Debian packages, tools and commands named
- appstream, appstreamcli (validate), appstream-generator
- gnome-software, plasma-discover, flatpak, limba
- fwupd
- apt (data download), tracker.debian.org
- SPDX licence identifiers
- DEP-11 (the older name for the Debian AppStream data, heard as "Debian extension project 11")
- appstream-util validate
- isenkram (UNCERTAIN, heard as "Eisencrumb")

## One line from the talk
"write meta-info files and submit them upstream"
