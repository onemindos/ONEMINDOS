<!-- SPDX-License-Identifier: Apache-2.0 -->
# Supporting Debian Edu / Skolelinux as a Product: Lessons Learned

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=rkWcNFa0JvM |
| Event and speaker | DebConf17 in Montreal (the room is welcomed to Montreal); speaker is a Debian developer from a small support team in Kiel, Germany, name not stated in the talk |
| Length | 27 min |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 1 — lowered from 2: almost all about people and school support; the one carry-over lesson (upstream everything, do not keep a private overlay) is already our house rule |

## The answer first
This is a story about supporting Debian Edu (also called Skolelinux, a ready-made Debian school server with clients) in schools in northern Germany. It has almost no technical content. The two useful lessons for OneMind are: send every change upstream to Debian, and be open with customers about problems.

## What the talk says
- [02:00] The speaker's small team does not sell a product to schools. It offers a partnership and support, with the aim of bringing free software into schools and learning from the schools.
- [02:52] In 2011 they planned their own big design for school IT. A teacher asked why they were reinventing the wheel, so they looked at existing options and picked Debian Edu. Its CD installer gave a working school server out of the box, while a commercial option failed to install.
- [06:44] A larger county project built on Debian Edu was seen as a failure because its work stayed in a separate package archive and never reached Debian. The speaker decided they must become Debian developers and push everything upstream.
- [08:44] Schools asked "it works at home, why not at school?". The main lesson: the key skill is listening and communicating. Treat people as partners, not as targets for a free-software mission.
- [10:44] A rival product is installed everywhere in a rigid way and is hard to change. Debian Edu can be adapted to each school's needs.
- [12:22] Lessons: do not impose or preach; do not chase customers (customers find them); do short-term action but long-term thinking; keep a team with one calm, friendly person who links to the school.
- [16:46] Because Debian has release cycles, customers must be brought along on upgrades, not left on one frozen image. Watch out for staff changes at the school, because a new head teacher may bring a different system.
- [17:15] The speaker is the only person on the team who deals with Debian, which they call not ideal; they want to involve the rest of the team.
- [21:37] Q&A: they use a ticket tracker (OTRS) and give each school an agent account so customers see everything, including mistakes. They say this openness comes from how Debian hides no mistakes.
- [26:13] End of Q&A: school IT is shifting from one server per school with local user management towards identity management at city or county level.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep our Debian changes as small as possible and offer fixes upstream; avoid a private overlay that drifts | Take | Our own .deb packages, Debian-native-first rule | The failed county project lost three years to an overlay that was never merged |
| Give customers a plan for staying current on updates, not a frozen image | Adapt | RAUC A/B updates, release plan | Their lesson on release cycles matches our update design |
| Show support status openly to customers | Watch | Support and docs for boxes | (our note) Nice idea, but only matters once we have outside users |

## Debian packages, tools and commands named
- Debian Edu / Skolelinux (installer, main server, diskless clients, terminal servers)
- OTRS (ticket system)
- LDAP management front-end for schools (name heard as "Goza", likely GOsa; UNCERTAIN)
- A rival school product heard as "iSurf" (UNCERTAIN)
- An e-learning package (name heard as "Elias"; UNCERTAIN)

## One line from the talk
"Don't be a missionary either."
