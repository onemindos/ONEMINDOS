<!-- SPDX-License-Identifier: Apache-2.0 -->
# What should be allowed to call itself "Debian"?

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=uuVfJLQKiNQ |
| Event and speaker | DebConf15 (2015), going by the archive link in the transcript header. An open group discussion (BoF) with many people speaking. Names are not clearly given. |
| Length | 45 min |
| Area | legal |
| Transcript source | local speech-to-text (names and terms may be wrong) |
| Worth for OneMind | 3 — tells us how to name ourselves next to Debian and where to send bug reports. No technical content. |

## The answer first
This is a 2015 group discussion about when a product may use the Debian name. Most people in the room agreed on three things. "Official Debian" means made and published by the Debian project. "Based on Debian" is a plain description that anyone may use if it is true. In between there is a grey zone, called "Debian" or something like "powered by Debian", and that zone needs rules and some human oversight. For OneMind the lesson is simple. Call the product "OneMind OS, based on Debian". Never call it "Debian" or "official Debian". Send our users' bug reports to us first, not to Debian.

## What the talk says
- [00:00] The moderator sets the topic. Companies make more and more ready-made images (cloud images, for example) and want to call them Debian for marketing. Debian wants a shared baseline, so a buyer knows what to expect when a product carries the name.
- [01:26] One speaker says Debian's brand rests on its stable releases and their heavy testing. Debian always installs the core system first and then adds packages, and that order is what gets tested. A system put together in a different order may not work, and Debian would then receive the bug reports for a setup it does not understand.
- [03:07] People compare Google's and Amazon's cloud images. Google's are clearly labelled as not official and modified. Someone objects [03:37] that the Amazon image needs Amazon's own non-free service to be built, so it should not be called Debian. Later [29:19] someone adds that it also includes the AWS command-line tool. Another person replies [31:58] that this tool is Apache-2.0 licensed, so it is not proprietary.
- [05:53] Tiers come up. "Official Debian" should be made by Debian developers, with the work handed to a team by the DPL (Debian Project Leader). "Based on Debian" is fine if it gives a Debian experience. Rescue disks built on the netinstall image are the example given.
- [07:20] One view: "based on Debian" is purely descriptive, and Debian cannot forbid it if it is true. A laptop sold with Debian plus Flash still "has Debian installed". A special "blessed" status would be something separate.
- [09:44] Someone says the text on Amazon's page presents the image as official Debian stable, which is wrong and needs fixing. Google asked on the debian-cloud mailing list before using the name. People accepted "Debian, but not official" because Google's changes were small, documented, free software, and meant to be fixed.
- [10:50] Bug reports: a derivative (a distribution built from Debian) should route its users' bug reports to itself first, as was discussed with Ubuntu. The room treats this as a polite request that is hard to enforce or detect. Debian keeps getting bugs it cannot reproduce because it does not have the system.
- [12:00] One proposal: a single shared build script for cloud images (bootstrap-vz is mentioned, UNCERTAIN) plus a test suite run on Jenkins. Images that pass Debian's chosen tests could then be called official.
- [13:01] A middle ground judged by eye ("obviously still Debian"): Debian with a newer kernel or a few backports is clearly still Debian. Some large companies give their Debian copies a different name only to stay clear of the trademark. The value of that work then goes to the other name (Ubuntu and a made-up "Oracle" example are used), not to Debian.
- [17:34] Three or four tiers are suggested: official; close-to-vanilla with small needed changes (kernel backport, driver, firmware) that should be honoured but checked; loosely modified installs; and full derivatives like Ubuntu or Mint.
- [18:54] Rules need to be easy to check and need a penalty when broken. The answers: the trademark (owned by SPI, the legal body that holds Debian's assets) lets Debian take legal action, and Debian could keep a page listing "certified" products.
- [20:57] A trademark point: a certification mark (like "certified champagne") cannot be owned by someone who also makes the product, so Debian can only use its normal trademark. Letting the mark be used without real quality control could weaken Debian's power to stop uses it dislikes.
- [23:15] The Debian Blends idea (a Debian "pure blend" is a custom set that stays inside Debian) is suggested as the existing word for close variants. Others say companies will not want that label. "Powered by Debian" is floated. One person says in the US the existing trademark would cover it. Someone else says a new filing would be needed.
- [25:52] Several people say this will be decided case by case by humans, with written agreements that Debian can later withdraw, for example if a company starts requiring proprietary drivers. A small-company view: conditions must be short, clear and fixed in advance, or people will just pick another name.
- [35:48] Conditions that companies said they could accept: DFSG-free software only (meeting the Debian Free Software Guidelines), a written list of where they differ from official Debian, and a review every quarter or year. Others point out that even Debian's own unofficial CD images (with contrib or non-free turned on) and backports sit in the grey zone.
- [37:25] One idea: Debian builds the cloud image on its own servers, and the cloud provider publishes that exact file with the same checksum. That would count as official. The OpenStack image script, now part of the Debian CD release process, is the example.
- [39:47] The #debian IRC help channel's practice: they help users on plain Debian media, often still help with small extras, and send Mint or Ubuntu users to those projects.
- [20:07] Testing: apart from the official CD and installer images and Google's images, almost no Debian-named image has a good test suite. The speaker wants more sharing of test suites but not as a naming rule.
- [28:04] If every package becomes reproducible, anyone could rebuild Debian from source on their own servers. The result is still Debian but not official, which is exactly the case large companies care about.
- [38:48] A cloud image built from Wheezy plus a few backports (cloud-init) was judged "probably not" plain Debian stable, though still fully made of Debian archive packages.
- [43:09] Near the end: anyone should be able to rebuild a "Debian"-named image on their own hardware from public instructions. Running stable with a backported kernel is still fairly "stable". Iceweasel (Debian's renamed Firefox) is given as the reverse case: Debian itself was on the other side of a strong brand.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Brand the product only as "OneMind OS", described as "based on Debian". Never "Debian" or "official Debian" in names, images or the website. | Take | Branding, website, installer | The room agreed "based on Debian" is a plain description anyone may use if true. "Debian" alone needs oversight. (our note) |
| Keep replacing NAME, PRETTY_NAME and HOME_URL in /usr/lib/os-release while keeping ID=debian and VERSION_ID for apt and k3s. | Take | Image assembly (os-release) | We already do this in the image assembly step. It matches "based on, not official". (our note) |
| Make bug reports from a box come to OneMind first: set our own vendor in /etc/dpkg/origins and point reportbug at our tracker, or remove reportbug from the image. | Adapt | Base image, support flow | The talk asks derivatives to take the first bug report themselves. Debian gets many bugs it cannot reproduce. (our note: check how reportbug reads the vendor before relying on it) |
| Publish a short "how OneMind differs from Debian 13" list (read-only root, A/B updates, extra .debs, firmware, kits) and update it each release. | Adapt | Docs, SBOM | This is the condition companies said they could meet. It also helps users and our Debian community standing. Our SBOM per image is a start. |
| Make the image reproducible from public sources and public instructions, using our pinned snapshot.debian.org setup. | Take | Image build | The talk wants anyone to be able to rebuild a Debian-named image from public instructions on their own hardware [43:21]. Reproducible builds are our own goal too. (our note) |
| Read the current Debian trademark policy and check our wording against it before launch. | Watch | Legal, marketing | This is a 2015 discussion. The policy may have changed since. (our note) |
| Ask Debian for any "certified" or "powered by Debian" status. | Not for us | n/a | No such programme was settled in the talk. We are a deliberate derivative anyway. |

## Debian packages, tools and commands named
- debootstrap — builds a bare Debian system into a folder — Debian tool (the talk says "a bootstrap"; UNCERTAIN which tool was meant).
- bootstrap-vz — builds cloud images for several clouds — UNCERTAIN; heard as "bootstrap.web". The speaker says Debian "already has" it.
- openstack-debian-images — script that builds the Debian OpenStack image — said to be part of the Debian CD release process.
- debian-cd (the CD team's tooling) — builds the official install images — Debian's.
- sbuild — builds packages in a clean chroot — Debian tool. wanna-build (heard "Wannabeuld") — the queue for the Debian build network.
- Jenkins — test automation server — mentioned only as an example, not as Debian's.
- cloud-init (heard "Cloud Unit") — sets up cloud machines at first boot — added from backports to the Wheezy images.
- Debian Blends / pure blends — custom Debian sets made inside Debian — a Debian concept.
- AWS CLI — Amazon's command-line tool — included in the Amazon image. Said to be Apache-2.0.
- Iceweasel — Debian's old renamed Firefox — Debian package at the time.
- contrib, non-free, backports — archive sections — turning these on was said to make an image unofficial.

## Open questions and things to verify
- This is a 2015 discussion with no decision at the end. Check the current Debian trademark policy and whether any "powered by" wording was ever adopted.
- Does reportbug on Debian 13 honour /etc/dpkg/origins and a vendor of our own for where reports go? (our note, needs checking)
- Speaker names are not clear. "Molloy", "Mjolnir", "Murray", "Brian", "Chris", "Neil", "Manoj", "Tomah" are speech-to-text guesses. UNCERTAIN.
- "Jesse" is the Debian 8 jessie release and "Weezy" is Debian 7 wheezy. "Contrid" is contrib. "DPS" is the DPL.
- The Amazon and Google image details describe 2015. Both have likely changed since, so do not cite them as current.
- Whether "powered by Debian" needs a new trademark filing was disputed in the room. UNCERTAIN.
- Our own note: we ship non-free firmware where needed. By the room's 2015 view, that already puts us outside "plain Debian", which is one more reason to say "based on Debian".

## One line from the talk
"You can't stop people saying it's Debian if it is Debian."
