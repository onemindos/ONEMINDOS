<!-- SPDX-License-Identifier: Apache-2.0 -->
# The Debian Free Software Guidelines

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=gitb4fEE6Sg |
| Event and speaker | The archive link points to DebConf5 (2005) and names Matthew Garrett; in the talk the host introduces the speaker as "Garrett". The host mentions nine days of DebCamp before the conference. It is billed as a BoF (open discussion), and several audience members speak at length. |
| Length | 48 minutes |
| Area | legal |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — useful grounding for our licence gate (AGPL, patent and trademark clauses) and for naming a Debian-based product; no new tools |

## The answer first

A discussion of how Debian decides whether a licence is "free", and of the hard cases that appeared after 1997: the AGPL network clause, patent-retaliation clauses, and trademark rules like Firefox's.
For OneMind it supports three habits: keep tracking licences per package (we do), treat AGPL as a real obligation when a service is used over the network, and never let our product name or branding suggest we are Debian or an upstream product we changed.
The single most useful thing: add trademark and patent-clause checks to the licence register we already keep, next to DFSG and AGPL flags.

## What the talk says

- [00:46] Framed as a BoF: a quick talk, then argument. The DFSG (Debian Free Software Guidelines) are part of Debian's Social Contract and list what freedoms a licence must give for Debian to call software free.
- [01:27] History: in 1997 Bruce Perens, then Debian Project Leader, wrote his criteria in reply to a licence posted on a list; most of the debate that shaped the wording happened on private lists or private mail, so the reasoning is lost.
- [02:42] The DFSG are close to the FSF's four freedoms (use, study, share, modify and share changes) plus a short list of allowed restrictions: you may require a name change, or that changes ship as patches. Freedom must apply to everyone, even people you dislike, and free software must be able to sit next to proprietary software on the same medium.
- [05:05] DFSG 8: rights must not be specific to Debian. A licence that only lets Debian modify the software is non-free. But read too literally, a GPL licence that gives Debian an extra right would also fail, which nobody wants. So one must ask why a clause was written, which is hard without records.
- [08:14] Open question: read the DFSG in today's more hostile climate, or as meant in 1997?
- [09:02] The GPL ensures users get source when software is distributed to them, but not when they only use it over a network (the "web loophole"). An audience member compares it to shell scripts calling GPL programs not becoming GPL themselves.
- [11:32] The Affero GPL (AGPL, heard as "Afro") adds one clause: if networked software offers its users a way to download its source, you may not remove that feature. The room sees it as a good goal but also a real restriction on modification; it is compared to the GPL's rule about keeping an interactive licence banner. It was made with FSF blessing and expected to fit GPLv3.
- [16:05] Any licence can be twisted by a pathological reading; it matters most when the copyright holder is the one doing it. Then Debian's better choice is usually not to ship.
- [17:01] Patents: little concern in 1997, but projects then started getting threatened. Two clause types: lose the patent licence if you sue the giver, or lose the whole copyright licence. The Mozilla Public License has both; the Apple Public Source License ends all rights even for non-software patents (the example: suing Apple over a case design). The MPL patent definition is read aloud mid-talk and found not to be limited to software either. No consensus exists in Debian, OSI or FSF on which clauses are acceptable.
- [24:57] Ideas: talk with OSI and FSF; the FSF's legal work had moved to the Software Freedom Law Center; PubPat is mentioned as building patent defences for free software.
- [25:58] Trademarks: Mozilla says modified builds may not be called Firefox, to stop spyware-laden copies using the name. The speaker finds it irritating but acceptable if renaming is easy. Pine's licence required a different version number for local changes.
- [31:16] Debian itself is a registered trademark; a "Trusted Debian" project was asked to rename and did.
- [32:42] Principle agreed with the LaTeX Project licence: a trademark can stop passing off, but cannot restrict computer interfaces, and a file name is an interface. So `/usr/bin/firefox` can stay while the menu shows Iceweasel. A court case about a trademark in a BIOS string is cited (details uncertain).
- [36:23] Closing point: stronger protections always cost some freedoms. Would the GPL itself pass Debian Legal if it were new today? Probably not easily. Debian should decide where it draws the line between restrictions and benefits.
- [39:54] Discussion: not every annoying licence term is a freedom issue; but vague licences scare careful people out of using their freedoms. Licence proliferation hurts; OSI had started pushing back. Getting Debian or OSI approval now has value, so some licence authors try to game it, while small projects mostly need help.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep the per-package licence register with DFSG and AGPL flags; add columns for patent-retaliation and trademark terms | Adapt | SBOM, licence tracking | The talk shows these are the clauses that cause real trouble; we already track DFSG and flag AGPL. |
| For any AGPL service we run on the box (Market apps), make sure the source link the upstream provides stays visible and our changes are published | Take | Market apps on k3s | The AGPL clause forbids removing that feature; (our note) our decisions record already says GPL/AGPL engines run unmodified or with changes in a public fork. |
| Never use "Debian" in our product name or logo; say "based on Debian" descriptively (our note: follow Debian's trademark policy; the talk only says Debian is a registered trademark) | Take | branding, installer, docs | Debian is a registered trademark and has asked a project to rename before. |
| If we ever patch a trademarked upstream (Firefox is the talk's example), rebrand its visible name but keep binary names and paths | Adapt | desktop, Market | The interface-versus-name principle from the talk. Our note: Debian's firefox-esr is fine to ship unchanged. |
| When a licence is ambiguous or the holder reads it oddly, do not ship it | Take | licence gate in CI | The talk's own conclusion; matches our "never someone else's trademark" rule. |
| Keep our own code under one well-known licence (Apache-2.0) and avoid writing custom licence terms for kits (our note) | Take | our .debs, kits | Licence proliferation and vague wording scare users and partners. |

We already have a licence-compliance workflow and engine licence rules in our decisions record; this talk adds the patent and trademark angle.

## Debian packages, tools and commands named

- DFSG — Debian Free Software Guidelines — Debian foundation document.
- Debian Social Contract — Debian's promise to users — foundation document.
- GPL (GNU General Public License), GPLv3 (then upcoming) — copyleft licence.
- AGPL (Affero General Public License) — GPL plus a network source clause.
- MPL (Mozilla Public License), APSL (Apple Public Source License) — licences with patent-retaliation clauses.
- LPPL (LaTeX Project Public License) — debated over a rename-on-modify rule.
- Pine licence (University of Washington) — required changed version numbers.
- BSD licence — permissive licence.
- Firefox / Iceweasel — browser and Debian's rebranded build at the time.
- debian-legal mailing list — where licences are reviewed.
- No software packages or commands are discussed beyond these names.

## Open questions and things to verify

- The talk is from 2005 (per the archive link). GPLv3 and AGPLv3 came out in 2007 and changed the details; check the current AGPLv3 section 13 wording, not the 2005 Affero clause.
- Debian later went back to the Firefox name (our note, verify the date); the Iceweasel point is historical.
- The "Trusted Debian" rename and who sent the request (names heard as Ben Collins or Martin Michlmayr) are UNCERTAIN.
- The BIOS trademark court case was not identified in the talk; UNCERTAIN.
- (our note) Confirm our licence register records patent and trademark clauses, not just the SPDX licence ID.

## One line from the talk

"A file name is a computer interface."
