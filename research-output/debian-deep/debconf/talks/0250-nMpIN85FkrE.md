<!-- SPDX-License-Identifier: Apache-2.0 -->
# Licenças e direitos autorais em software: entenda como isso funciona (Licences and copyright in software: how it works)

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=nMpIN85FkrE |
| Event and speaker | MiniDebConf Belo Horizonte 2024 (from the archive link in the transcript header); speaker not clearly named in the talk (he uses "Heriberto" as an example author name and says he learned licences as a Debian packager and sat the Debian Developer exam; identity UNCERTAIN) |
| Length | 54 minutes |
| Area | legal |
| Transcript source | local speech-to-text (errors in names and terms are possible); the talk is in Portuguese |
| Worth for OneMind | 3 — a clear plain-words primer on licences, copyleft, DFSG and licence clashes; exactly the background the founder needs for our licence-tracking gate |

## The answer first
This is a beginner course on software licences from a Debian point of view. It gives OneMind a simple mental model (what is allowed is only what the licence says), the Debian "castaway" test for freedom, and a list of licence pairs that cannot be mixed. It does not talk about tools, so it changes no code, but it supports our DFSG check. It says almost nothing on AGPL; network-protection licences appear only as a label on one chart ([23:27]).

## What the talk says
- [01:22] A licence says what you may do with software. If it does not say it, you may not do it. Code with no licence cannot legally be used, and a distribution cannot package it ([04:23]); his example is code on a public code site with no licence, which you may not even download ([03:09]).
- [06:59] A licence is a contract between parties, not a law. It sits under the law, and a clause that breaks local law can be void in that country. Licences also depend on interpretation: the Free Software Foundation and the Open Source Initiative sometimes disagree on whether a licence is free ([05:49]).
- [08:07] "Derived work" means something built from an existing work, even from a few lines. "Viral" means a licence forces derived work to use the same licence. Copyleft means derived work must stay free; he says it usually leads to viral spread ([15:07]). Public domain is hard because each country has its own rules and there is no world standard ([09:34]).
- [11:16] Copyright (authorship) and licence are different things. Original authors' names stay on reused code, even in free software, and contributors are normally credited too ([13:46]).
- [16:47] Licence families: proprietary (no source, limits you), permissive (BSD, MIT: you may even close and sell the result, and he says Windows and macOS contain FreeBSD code) and restrictive or copyleft (GPL: derived work must stay free). Multi-licensing is possible with "and" or "or", and the texts must not clash ([22:13]).
- [23:42] A 2018 scan he quotes found MIT the most common licence, with permissive licences gaining ground over restrictive ones since 2012.
- [26:25] Free software is a social movement with four freedoms (run, study, share, share changes; [32:36]). Open source is a working method. He says the open source definition came out of Debian's DFSG (Debian Free Software Guidelines; [28:05]). Some distributions and tools mix in non-free parts: he names Kali and Xplico, and one tool with a licence that bans government and military use ([29:34]).
- [33:43] DFSG points 5 and 6 ban discrimination against people, groups or fields of use. His example is a licence that forbids use by terrorists: that would not be free.
- [34:54] Debian has three freedom tests: castaway on a desert island, dissident, and "tentacles of evil" (the last two only named). The castaway test imagines someone alone on an island with a solar laptop who cannot send anything back ([36:25]). If a licence needs you to mail patches to the author, it is not free ([42:04]). A licence that is silent on modifying is also not free ([45:15]). Hard cases are debated on the debian-legal list and sometimes settled by a vote of developers ([35:20]).
- [47:01] A licence belongs to a software version, so it can change in the next version. A sole author can relicense, even from GPL to BSD; with many authors all must agree ([49:31]).
- [51:19] Known clashes: GPL 2 with Apache 2, and GPL 2 or 3 with the old 4-clause BSD; GPL 3 works with Apache 2; GPL 2 and 3 work with MIT and 2- or 3-clause BSD. Relicensing example ([50:15]): XFree86 changed licence in 2004 and the community forked it as Xorg.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Make "no licence means no use" a hard rule in our licence gate: block any package or kit without a clear licence | Take | Licence tracking, SBOM, signed kits | Matches the talk's first rule and its point that a distribution cannot package unlicensed code |
| Add a licence-clash table (GPL 2 vs Apache 2, GPL vs 4-clause BSD) to our review checklist for kits | Adapt | Market kits, our own .deb packages | We mix many licences in one image; the talk shows clashes exist even among free licences |
| Use the castaway test as the plain founder-level test for any odd licence (field-of-use bans, "mail patches to me") | Take | DFSG check, non-free firmware decisions | Easy to apply without a lawyer; the link to non-free firmware is our note |
| Subscribe to debian-legal for hard cases | Watch | Licence tracking | The speaker calls it low traffic and a good place to learn |

## Debian packages, tools and commands named
- DFSG (Debian Free Software Guidelines)
- debian-legal mailing list
- Licences named: GPL 2, GPL 3, Apache 2, MIT, BSD 2/3/4-clause
- Kali Linux and Xplico (examples of mixed or non-free content)
- XFree86 and Xorg (relicensing example)

## One line from the talk
"If it is not written in the licence, you cannot do it." [03:02] (translated from the Portuguese)
