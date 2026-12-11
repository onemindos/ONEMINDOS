<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian Cloud Team BoF

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=BLdYYVT2lrU |
| Event and speaker | DebConf18 (the speakers say they are in Taiwan; the archive link dates it 2018-07-30). A BoF (open discussion) led by several Debian cloud team members. First names heard: Steve, Tomas, Helen; an audience member, Kay, says they work at Microsoft. Full names not stated in the talk. |
| Length | 50 minutes |
| Area | cont |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — good background on building trusted official images and on the "auto-update or not" debate; the tooling details are from 2018 |

## The answer first

This is a 2018 round-table of the team that builds Debian's official cloud images. It covers why "official, signed, built on our own machines" images matter, moving all images to one build tool (FAI) with shared configuration classes, a slimmed "cloud" kernel that halved boot time, a staged test pipeline, and a long debate about automatic security updates.

The single most useful thing for OneMind: their staged test idea (check the image file, boot it locally, then test on the real target) and their rule "build only on infrastructure we control" match what we already do. The update debate confirms our choice: whole-image A/B updates at a controlled time beat package-by-package automatic upgrades at random times.

## What the talk says

- [00:43] The session is a conversation, not a lecture. The team asks who uses Debian cloud images and invites help.
- [02:03] Status since last year: a sprint (a few days of focused team work) in Seattle; build tooling being moved to FAI (Fully Automatic Installation, a Debian tool now also used to make disk images); image test scripts exist but are not wired into the build and do not cover every cloud yet. All repositories moved to Salsa (Debian's GitLab).
- [03:37] Sprints so far were hosted by Google and Microsoft; DigitalOcean offered to host the next one. Staff inside Amazon, Microsoft and Google work directly with the team.
- [04:57] The goal: official images that the community trusts, signed by Debian and put through Debian QA, built on a Debian-owned build machine (heard as "Casulana"). Planned tests: inspect the image file without booting, boot it on a local machine, then deploy on each provider.
- [06:02] A new "cloud" kernel flavour exists: an extra Debian kernel package with hardware cloud machines never have (old laptop card slots, webcams and so on) removed from the kernel config. It boots faster and is smaller. The kernel team and FTP masters accepted it.
- [06:59] Docker and Vagrant images are not made by this team; the speakers think other Debian people make them (Docker once by one person, Vagrant by another) and admit they have not yet talked to them. The confusion over "who makes the real one" is exactly why official images are needed: users ask how they can know an image is really Debian and has no malware.
- [09:48] OpenStack images exist for amd64 and arm64; they would like ppc64el but have no cloud to test on.
- [11:18] Debian has far too many image-building tools (around a dozen were counted). The team agreed to use one tool for all images, because the images share far more than they differ.
- [13:16] Why FAI: configuration is separate from the build scripts and is published, and it uses "classes" (layers): a base class, a cloud class, then one class per provider that adds or removes packages. Anyone can reuse the classes for their own images. Missing pieces: automatic CI builds on the Debian machine, and documentation.
- [16:38] They keep the principle of building on machines Debian controls, even though providers offer VMs. Goal: CI watches the Git repos, builds, tests, then pushes to providers (today three, done by hand).
- [19:02] Current and planned cadence: daily images for OpenStack and Azure, weekly test builds, daily builds for CI checks only, and a rebuild whenever the main or security archive changes.
- [20:00] No single status dashboard exists. Ideas for volunteers: a web page where smaller clouds register to get images, an "image finder" to locate the official image ID per region, and a proper multi-stage test system (Salsa's basic CI is too limited for that).
- [25:11] Builds should run inside a clean throwaway VM; today members run FAI on their own computers. A KVM launch script in the repo may do this. Building needs little hardware.
- [27:19] Provider agents (small background programs that inject SSH keys and report monitoring): Microsoft's agent is already in Debian stable; Google's lives in Google's own repository due to licence and quality issues. Rule: anything in an official image must be free software in the main archive. The release team allowed a stable update of the Azure agent, since such leaf packages rarely break other things.
- [35:20] They are discussing a formal agreement, probably through SPI (Debian's legal umbrella), to list images in provider marketplaces, plus role accounts so machines can publish images without personal logins.
- [38:30] The slim cloud kernel roughly halved boot time; more can be trimmed.
- [39:25] Long debate on automatic security updates at first boot. For: big hosts fear one hole spreading over 100,000 machines. Against: an update can restart a database mid-business-day; updates at random times are bad; short-lived VMs care about every second of boot; 10,000 VMs updating at once overload a mirror. The Debian security team is said to dislike unattended-upgrades' design. Ideas: staged rollouts, a cloud-init policy flag, or separate short-lived images.
- [48:36] The Microsoft attendee says most internal users of their auto-updating base image switch auto-updates off because it breaks production; the best answer is making custom images easy.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep whole-image A/B updates at an owner-approved time instead of package auto-upgrades on the box | Take (we already do this) | RAUC updates | The talk's debate (random times, breaking production, mirror storms) is the case for our model; our audit already explains why `unattended-upgrades` is only for writable developer installs |
| Keep a staged test ladder: inspect image offline, boot in QEMU, then real hardware | Take (partly done) | QEMU T1-T5, hardware lab | Same three stages the cloud team planned; our missing stage is automated real-board tests |
| Keep building only on machines we control, never on donated provider VMs, and sign the result | Take (we already do this) | CI, self-hosted runners, signed images | Trust in "is this really ours?" is the talk's core reason for official images |
| Use a layered config model (base, then role, then board) for hub/worker/leaf images | Adapt | Image build (`os/boards`, rootfs layers) | FAI's classes are a clean pattern even if we keep our mmdebstrap-style builder (our note) |
| Consider a trimmed kernel only if boot time on small boards becomes a problem | Watch | Kernel variants | Debian ships a cloud flavour for VMs; it lacks drivers real PCs need, so it fits only VM test images (our note) |
| Require every add-on agent in an image to be free software from a trusted, maintained source | Take | Kits, Market, licence tracking | Mirrors the team's rule for provider agents; fits our DFSG/AGPL flagging |
| Publish an "image finder" style page listing each signed release and its hashes | Watch | Release, installer image | Users found official images hard to identify; a release index helps owners verify (our note) |

## Debian packages, tools and commands named

- fai (FAI, Fully Automatic Installation) — installer and image-building tool with config classes — talk says the team builds images with it; it is a Debian tool
- linux-image-cloud flavour — slim kernel for cloud VMs — talk says accepted into Debian (exact package name not spoken; the cloud-amd64 name is our note)
- waagent (Azure Linux agent, heard as "Vala"/"Avala") — Microsoft provider agent — talk says it is in Debian stable
- Google guest agents — provider agent — talk says kept in Google's own repository, not in Debian
- cloud-init — first-boot setup tool for VMs — mentioned as the place for a policy flag
- unattended-upgrades — automatic package updater — discussed; in Debian
- Salsa / Salsa CI — Debian's GitLab and its CI — named
- launchkvm.sh — script in the team repo to build inside a KVM VM — not a Debian package (name heard, UNCERTAIN)
- bootstrap-vz (heard as "Booster Visit") — older image builder they moved away from — UNCERTAIN

## Open questions and things to verify

- All of this is from 2018. Debian's cloud images have since moved fully to a FAI-based "debian-cloud-images" pipeline on Salsa; check the current state before citing anything (our note).
- The build machine name was heard as "Casulana"/"Kazulana"; spelling UNCERTAIN.
- Which exact unattended-upgrades design problems the security team raised is not explained in the talk.
- "Half the boot time" for the cloud kernel is a spoken estimate, no measurement shown.
- Names: "Zego" is likely a long-time OpenStack image maintainer and "Poltag" likely a Debian Docker image maintainer; both UNCERTAIN.
- Whether the cloud kernel would boot our lab VMs on the Dell R530 (our note): untested.

## One line from the talk

"we build our images on infrastructure that we control."
