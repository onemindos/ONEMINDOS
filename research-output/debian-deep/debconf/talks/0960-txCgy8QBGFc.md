<!-- SPDX-License-Identifier: Apache-2.0 -->
# Shared trial is not real freedom: knowing and marking free-software copyright through the DFSG (title translated from Chinese)

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=txCgy8QBGFc |
| Event and speaker | DebConf18 Open Day (per the archive link in the transcript header); speaker is a Taiwanese open-source licensing legal adviser who gives a name in the talk, but the speech-to-text garbles it (UNCERTAIN) |
| Length | 65 min |
| Area | legal |
| Transcript source | local speech-to-text (errors in names and terms are possible); the talk is in Mandarin Chinese and is summarised here in English |
| Worth for OneMind | 3 — good plain-language grounding for our licence tracking and the "is it really free" check; not a Debian-technical talk |

## The answer first
A legal adviser explains why "free to download" is not "free software", and uses the ten Debian Free Software Guidelines (DFSG) as a test. He also shows how to mark copyright properly. For OneMind this backs our DFSG and AGPL licence gate, and says what our own kits and packs should carry.

## What the talk says
- [01:15] Most company licence trouble he sees is not about open source at all. It is about shareware (free to try, paid to ship), which looks free but is not.
- [02:44] Fear of the GPL "infecting" a whole product is overblown. In the roughly twenty lawsuits he knows of, owners asked for the GPL part to be opened, not the whole product, and damages were small next to the Oracle versus Google case.
- [08:11] Oracle versus Google is about shareware, not open source. Oracle's own Java kit carries a binary licence with "commercial features", while OpenJDK is GPL with a linking exception. Firms using the first for products can be billed.
- [17:35] The ten DFSG points in plain words: free redistribution, source included, derived works allowed, author's source may be kept separate via patches, no discrimination against people or uses (such as commercial use), the licence must travel with the software, not tied to Debian, must not infect other software. GPL, BSD and Artistic are named as fitting.
- [24:30] The DFSG also reaches trademarks: Debian once renamed Firefox to Iceweasel because the logo rules were not compatible. The two Mozilla bodies later said they would not act against Debian.
- [27:02] His quick test for any licence: it is non-exclusive, cannot be withdrawn, is royalty-free, gives no warranty, and sets no limit on place, time or purpose. Example (a virtualisation product, heard as "Zen" and 7.3; UNCERTAIN): the vendor cut features from the free build in the new version, but the old version stays usable because the grant cannot be taken back.
- [38:36] Copyright notice: symbol, year, name. Protection is automatic today, but a notice gives stronger legal footing (US and Taiwan law bar removing it) and eases later claims. Keep names in version control, a change log or file headers; GPL and Apache require saying who changed what and when.
- [32:01] Japanese makers (he names Sony, Toshiba, Panasonic) fund a shared long-term support kernel, because their products must be supported about ten years and the upstream kernel moves too fast. This is only possible because free licences cannot be withdrawn.
- [34:40] OpenChain (Linux Foundation): a company programme that trains staff in licence rules and tests them, so engineers use open-source parts in a compliant way.
- [44:05] Q and A: the GPL text may be reused for your own licence if you do not call it GPL.
- [50:56] Q and A: code on a public hosting site with no licence file is not free to use; under Taiwan law unclear licence terms count as no licence.
- [57:20] Q and A: contributor agreements (CLA) let a project change licence later, but only work when contributors trust the project; the VLC relicensing needed asking many authors.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Add a rule: any add-on, kit or pack with no licence file is treated as not licensed, and blocked from the Market | Take | Market kit signing and licence gate | Matches the talk's point that silence means no permission |
| Keep a per-package copyright and licence file in our own .deb packages, with year and holder | Take | Our .deb packages, SBOM | Talk: a notice with year and holder gives legal footing; (our note) it also gives a clean audit trail |
| Watch for "free to try, pay to deploy" components; (our note) vendor SDKs and non-free firmware are the likely cases | Adapt | Image build licence tracking | Our DFSG check should flag them as shareware, not only as non-free |
| Decide early whether outside contributors sign a CLA or only certify origin | Watch | Project governance | Changing licences later is slow without one |

## Debian packages, tools and commands named
- Debian Free Software Guidelines (DFSG) and its FAQ draft
- openjdk (versus Oracle JDK)
- iceweasel (the Firefox rename)
- A virtualisation product heard as "Zen" (7.3 feature-cut story, UNCERTAIN; may be XenServer)
- OpenChain; Long Term Support Initiative (Japan)
- Licences named: GPL v2 and v3, LGPL, Apache 2.0, MPL 2.0, EPL 2.0, Artistic, ODbL
- No commands

## One line from the talk
No direct quote used; the talk is not in English.
