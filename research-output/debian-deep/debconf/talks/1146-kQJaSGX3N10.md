<!-- SPDX-License-Identifier: Apache-2.0 -->
# Cloud Images BoF

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=kQJaSGX3N10 |
| Event and speaker | Led by a person who introduces himself as Steve (first name only); the archive link in the transcript header points to DebConf16, 2016. Many audience voices. |
| Length | 51 min |
| Area | cont |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — a debate on what makes an image "official Debian" and how small it should be; good rules of thumb for our own image and our use of the Debian name |

## The answer first
The room argues over what an "official" Debian cloud image should contain. The clearest rules: built by Debian people on Debian machines, main archive only, tiny, with every change documented and the build reproducible. These match our own image approach and give us a checklist for how we describe OneMind OS.

## What the talk says
- [01:10] A BoF is a discussion session. Debian runs on thousands of cloud machines, but every provider ships its own variant, and only one image is official. Unknown extra software in "Debian" images harms trust and the trademark.
- [04:28] Draft rules: official images are made by Debian people on Debian machines, and contain only the "main" archive (free software), nothing from contrib or non-free. Customisation by others is allowed but is "based on Debian", not official.
- [06:35] Hard cases: drivers that live outside main (for example VirtualBox guest additions), and at [12:46] some platforms that need a closed agent (Rackspace is the example). The leader says these will not go into official images; "official" means Debian main only (stated at [08:11]).
- [15:15] Contents: a plain stable image with only main, a second one with a few tightly controlled backports (newer kernel or cloud tools), and maybe a richer one, ideally two or three images in total rather than one per provider. Every change must be stated clearly ([11:05]).
- [11:15] cloud-init (a boot-time service that sets up the machine for its platform) should be in official images. Per-provider variants are debated ([18:04]), because wrong cloud-init "data sources" can add minutes to boot.
- [20:10] Security: rebuild images whenever a security fix lands. Unattended upgrades by default are contested, since a database may restart unasked, and 1,000 machines updating together is a risk. A full upgrade on first boot is another idea.
- [24:30] Quality checks are weak today (often only "it boots"). A test plan, a sprint (Google offered to host one in Seattle) and a mailing-list summary are proposed.
- [28:46] Anyone calling an image Debian should at least document what they changed. A build manifest (for example from bootstrap-vz) is called "executable documentation" at [29:29], and images should be reproducible and verifiable ([29:55]).
- [31:00] There are too many image-building tools (more than ten were counted at an earlier DebConf); the leader wants to settle this at a sprint, not in the room.
- [36:27] Minimal base image: arguments about size were dismissed as a red herring; a smaller security footprint and less complexity matter more ([38:43]). Whether SSH belongs in the base image was left open ([42:07]).
- [19:51] Official images are complete images that boot directly, with no installer step. At [45:37] a participant argues they should use what debian-installer picks (for example grub) so Debian users are not surprised; the policy for "official" can be narrower than what Debian chooses to produce ([48:03]).

## What OneMind should do with it
| Action | Verdict | Which part of our OS | Why |
|---|---|---|---|
| Publish a build manifest and keep builds reproducible with every change from Debian listed | Take | Pinned-snapshot image build, SBOM | The leader says documented, reproducible, verifiable builds "will solve a lot of the issues" about trust in images |
| Keep the base image minimal and judge it by attack surface, not megabytes | Take | Image package list, kiosk and roles | The talk argues footprint and complexity matter more than size (our note: this fits our read-only root) |
| Be clear on non-free firmware: label it as an extra, never mix it into the "main only" base | Adapt | Firmware packages, licence tracking (DFSG) | The talk's official images are main-only (our note: we need firmware for old PCs and Pi boards, so we must label it clearly) |
| Use a first-boot step (like cloud-init) for per-box setup instead of per-box images | Watch | Box setup, roles hub/worker/leaf | Our note: Debian has cloud-init, but our setup flow may already cover it |

## Debian packages, tools and commands named
- cloud-init (data sources, config drive)
- bootstrap-vz (image builder, UNCERTAIN spelling "Bootstrap visit")
- debian-installer, grub, syslinux
- unattended-upgrades, policy-rc.d
- backports (stable-backports)
- vagrant images, openstack images, pinentry
- ansible, puppet, chef (UNCERTAIN: "Shuf")

## One line from the talk
Cloud images "need to be reproducible. They need to be verifiable."
