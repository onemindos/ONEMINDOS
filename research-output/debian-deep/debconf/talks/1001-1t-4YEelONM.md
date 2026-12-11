<!-- SPDX-License-Identifier: Apache-2.0 -->
# Official Debian releases for the cloud (Releases oficiais de Debian para Cloud)

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=1t-4YEelONM |
| Event and speaker | Mini-DebConf Curitiba 2018 (per the archive link in the transcript header); speaker gives the first name Ellen and says she is a developer at Collabora |
| Length | 46 min |
| Area | cont |
| Transcript source | local speech-to-text (errors in names and terms are possible); the talk appears to be spoken in Brazilian Portuguese and the transcript is a rough English rendering, so wording is uncertain in places |
| Worth for OneMind | 3 — a clean build, test, sign, publish plan for official images; plans only, nothing was built yet |

## The answer first
Debian's cloud team wanted every release to produce signed, tested machine images for each cloud provider, built on Debian's own machines. The useful part for OneMind is the pipeline shape: build inside an isolated VM, test in three stages, sign, publish, and run a weekly image from testing. Nothing was in production at the time.

## What the talk says
- [02:19] Context: "cloud" here means renting a remote machine (virtual or bare metal) from AWS, Google, Azure, DigitalOcean or OpenStack. Each provider offers a ready-made Debian image, and they are not identical.
- [05:45] Why they differ: each image carries the provider's "agent", a background program that applies settings sent from the provider's web page or API (add a user, a network, a start-up script). The agents are open source, but nobody can easily prove the running image matches the code.
- [07:04] Problem: each provider builds its own image, the agents are not in Debian's archive, tests are thin (mostly "does it boot"), and quality varies.
- [09:33] Goal: official images made on Debian machines, with only free packages from main, built and tested by the community, so one fixed bug helps every provider. Rules cover content (only main) and who builds (Debian infrastructure).
- [12:14] Plan for stable: build, test, sign and publish (run by hand at first) at each release and point release, and on security or stable updates. A separate unpublished "stable QA" image is for manual checks. Testing gets an automatic weekly image plus an unsigned daily test build; a failed weekly build is no problem.
- [17:30] Tooling: FAI (Fully Automatic Installation, here heard as "FI") builds images. Config is layered: a generic base, then small per-provider overrides (agent package, SSH rules, open ports). Builds run inside a KVM virtual machine under a separate user, then the image is copied out, for safety.
- [20:14] Three test kinds: static (mount the image and inspect files), local (boot it in a VM, no cloud credit used) and remote (deploy to the real provider and try the API). Providers give Debian credits and accounts. Test code was in Python.
- [14:22] A second pipeline would build and test images with packages from a private repository or PPA, so a provider can try a new agent before it goes into stable and breaks the image.
- [25:32] Status: only the AWS image used FAI so far; tests were drafts for AWS and Google; a build host at Debian was set up. Nothing was in production.
- [26:37] Open debate: providers want new agent features in stable, which stable does not allow; some argue agents are not core system and could be allowed if well tested. Not settled.
- [33:12] About 15 people met at the sprint, which was hosted by Microsoft [37:19]. [39:26] Q and A: the APT key list shows whether an image trusts only Debian's keys. [43:00] Speaker was told most large cloud users run Debian.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Copy the three-stage test ladder: static inspect of the image, local QEMU boot, then a real-target boot | Adapt | QEMU boot batteries T1-T5, hardware lab | (our note) the talk's third rung is a real cloud provider; for us it maps to real boards, where we have a gap |
| Keep image builds inside a throwaway VM as a separate user, never on the host | Take | CI with self-hosted runners, image build | Same isolation the talk recommends; limits damage from a bad build script |
| Add a check that the image's APT trust list holds only the keys we expect | Take | Image checks, CVE and SBOM gate | Cheap proof that no extra repository was slipped in |
| Offer cloud-init style first-boot setup only if we ever ship a cloud image | Watch | Hub role on a rented server | Our target is home and field boxes, not cloud |

## Debian packages, tools and commands named
- fai (Fully Automatic Installation; heard as "FI"), by Thomas Lange
- cloud-init (first-boot configuration)
- KVM and QEMU for local test boots
- apt-key list (to see trusted repository keys)
- Debian Salsa (code host), Gobby (shared notes tool), a Debian build host called Casulana (spelling UNCERTAIN)
- Jenkins and Rundeck (CI tools raised, none chosen)

## One line from the talk
No direct quote used; the transcript is a rough rendering of a Portuguese talk.
