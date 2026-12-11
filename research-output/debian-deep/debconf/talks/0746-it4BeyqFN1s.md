<!-- SPDX-License-Identifier: Apache-2.0 -->
# Extrepo

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=it4BeyqFN1s |
| Event and speaker | MiniDebConf Online (2020 per the archive link), first talk of day one; speaker heard as "Roger Verhelst" (probably Wouter Verhelst, UNCERTAIN), Debian developer since 2001, works on the Belgian electronic ID software |
| Length | 21 |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 4 — a Debian-native, signed way to add outside package sources, and a model for how our kits and Market sources should be trusted |

## The answer first
extrepo is a Debian tool that turns on outside (third-party) package repositories from a signed, reviewed list, so the chain of trust runs unbroken from your install media to that outside repository. No "curl | sudo bash".
For OneMind it is the Debian-native answer whenever a box or our build needs a non-Debian apt source, and its design (signed YAML catalogue, one key per source, a free/non-free label per source) is a good template for our kit catalogue.
Most useful step: use extrepo (or its pattern) instead of hand-written apt sources for any third-party repo we rely on.

## What the talk says
- [00:33] The speaker maintains the Belgian eID software, shipped as an outside repository; that showed him Debian handles third-party repositories badly.
- [02:43] Today's habits are poor: piping a downloaded shell script into a root shell; installing one unsigned .deb that also drops in a repository key and source (the Google Chrome way); long manual instructions; or nothing at all.
- [03:44] The unsigned-package route can be swapped by an attacker, and its forced repository setup clashes with other install methods.
- [05:04] macOS and Windows keep software signed through their own certificate authorities and stores. Linux usually breaks the trust path once you add third-party software. Ubuntu PPAs (personal package archives) are the free-software exception with a full chain of trust.
- [06:53] extrepo's idea: one central source of truth for apt configuration, signed, so trusting your Debian install disk also means trusting the outside repository you add later.
- [07:23] It works from a signed metadata repository listing known outside repositories; anything not listed cannot be managed by it.
- [07:41] Four commands: enable, disable, search, update. update re-downloads the key and rewrites the configuration (useful when keys change) and implies enable.
- [08:42] Demo: enabling VSCodium (the free build of VS Code) writes a source file silently; disable keeps the file but marks it disabled.
- [10:43] Each source uses "Signed-By" pointing at its own key file, so a key is only trusted for its one repository. This came from feedback on a Debian mailing list (name garbled in the captions).
- [11:01] Metadata is simple YAML (a template.yaml explains it). Perl scripts split it per Debian release (for example buster, bullseye, sid) so a machine only fetches its own release's index.
- [11:43] The index is signed by a GitLab runner on the speaker's own server, locked down to sign only this repository, and served from GitLab Pages on Salsa (Debian's GitLab). Changes come by merge request with CI checks; repository owners are encouraged to send them.
- [13:48] The template keys are copied into a ".sources" file, which is in the deb822 format (a structured apt source file) and differs from the old one-line ".list" syntax.
- [14:28] Each entry states a policy: main, contrib or non-free, meaning whether it is DFSG-free (free by Debian's rules), per component or for the whole repository. Contact and bug fields and the GPG key are included; the key is required.
- [15:58] Future: more repositories and volunteers, installer support (enable outside repos just before the apt step; the captions say "preceding", probably preseed, UNCERTAIN), a package-based distribution channel that Debian's admins prefer, and GUI front-ends like GNOME Software.
- [17:27] Q&A: Ubuntu packages extrepo but it would add Debian repositories; the format could support Ubuntu later. Signing uses a shell (not Docker) runner, only on the master branch, with plain GPG; CI config changes get close review. Odd suites (for example a vendor using "jessie" for everything) can be overridden per release.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Use extrepo, not curl-pipe or hand-made sources, for any third-party apt repo in our build or on boxes | Take | Image build, offline packs | Debian-native and keeps the signed chain; fits our house rule |
| Give every outside source its own key with Signed-By in deb822 .sources files | Take | Image build, apt config | Limits damage if one vendor key leaks |
| Model our kit/Market catalogue on extrepo: signed YAML index, one key per publisher, a licence label per entry (our note) | Adapt | Kits, Market, licence tracking | Same problem; the main/contrib/non-free field maps to our DFSG/AGPL flags |
| Sign our catalogue with hardware keys and TUF, not a runner holding a key file (our note) | Adapt | TUF, YubiKey ceremony | The talk admits a signing key on a server runner may not be ideal long-term |
| Pin which extrepo entries an image may enable, and snapshot them (our note) | Adapt | Reproducible image, SBOM | Outside repos change; reproducible builds need fixed versions |
| Watch for installer/preseed support in extrepo | Watch | Signed installer | Would let first boot add approved outside repos cleanly |

## Debian packages, tools and commands named
- extrepo — enables known third-party apt repositories from signed metadata — talk says Ubuntu packages it and a separate packaging repository exists.
- extrepo enable / disable / search / update — its four commands.
- extrepo-data (our name for the metadata repo; talk calls it the metadata repository on Salsa) — UNCERTAIN as a package name.
- apt deb822 .sources and legacy .list files — apt source formats — in Debian.
- Signed-By — apt option tying a key to one source — in Debian.
- GPG — signs the metadata.
- GitLab CI / GitLab Pages on Salsa — Debian's GitLab hosting for the index.
- Perl — scripts that process the YAML.
- preseed — Debian installer automation, probably what the future-work idea refers to (UNCERTAIN, captions garbled).
- GNOME Software — named as a possible front end.
- Ubuntu PPAs, VSCodium, Google Chrome repo, Belgian eID repo — examples.

## Open questions and things to verify
- Talk is from 2020 (buster/bullseye era). Check extrepo's state in Debian 13: number of entries, whether the index is now shipped as a package, how signing is done today (our note).
- Does extrepo have an offline or pinned mode for air-gapped boxes? Not discussed.
- Whether the talk's planned installer support was ever added is not stated.
- Speaker name heard as "Roger/Roder Verhelst"; reading it as Wouter Verhelst is our guess, not stated in the talk.
- How a box would update extrepo's key list when offline (key rotation) is not covered (our note).

## Plain words
- Third-party repository: a package source run by someone other than Debian.
- Chain of trust: each piece is signed by something you already trust.
- deb822: a structured, key-value format apt uses for source files.

## One line from the talk
"it's a mess and it should be better."
