<!-- SPDX-License-Identifier: Apache-2.0 -->
# How LTS goes beyond LTS

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=HuurhmYtSVk |
| Event and speaker | MiniDebConf Toulouse, held at Capitole du Libre (the host says so; the archive link says 2024). Speakers: Roberto Sanchez and Santiago (surname not stated), who say they manage the Debian LTS team. |
| Length | 30 |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — good background on who keeps a Debian release safe in years 4-5, and a clear warning that Go and Rust programs get little security-update help |

## The answer first
Debian LTS (Long Term Support) is the paid team that keeps each Debian release getting security fixes for up to five years after release. This talk shows the team now also fixes the same bugs in newer releases, writes tests, and works with upstream projects. For OneMind on trixie, it means our base can stay patched for about five years. The most useful warning: the speakers say Debian's security team generally does not issue updates for statically linked Go and Rust packages, so for our Go-heavy stack (k3s, NATS, our own daemon) we must track and rebuild those ourselves.

## What the talk says
- [00:30] The talk follows last year's "LTS starts in unstable" talk (given in Cambridge). The goal now is to show work the LTS team does beyond the old release itself: in newer releases, upstream and the wider free software world.
- [02:20] LTS is in its 10th year. The first LTS release was Debian 6 "squeeze"; every release since has had five years of security support. Main goal: timely security updates for a CVE (a public ID for a known security hole). Second goal: spend spare funding on Debian security in general.
- [04:03] Freexian (heard as "Freaksian") pays the contributors. Most time goes to package updates; paid members may spend up to 25% on non-package work such as test frameworks, autopkgtests, and the security tracker.
- [05:03] "Package work" includes preparing the same fix for stable, stable-security, proposed-updates and sid (unstable), and writing patches for upstream when upstream has none.
- [06:30] A tooling gap: no good way to do security updates for languages that favour static linking (code copied into each program), like Go and Rust. The speaker says the security team generally does not do updates for these because it is too hard; LTS contributors could build such tooling.
- [07:18] Managers look for outside help (they named Samba and MariaDB) and run long internal efforts, such as sendmail (which they found is orphaned, meaning it has no maintainer) and Apache 2.
- [10:25] Maintainers increasingly help LTS directly: the PostgreSQL maintainer prepared an LTS update himself; the curl maintainer is clearing all open CVEs and using it to mentor Brazilian newcomers.
- [12:25] More maintainers now keep an LTS branch inside their own Salsa repo instead of LTS forking it. Following DEP-14 (a Debian layout convention for Git packaging repos) makes this smoother and gives one shared CI.
- [14:10] Two high-profile examples: the "Rapid Reset" attack (the talk does not say HTTP/2; that is our note), including fixing regressions in Tomcat caused by upstream patches; and "Blast RADIUS", an authentication bypass (the talk says "radius"; the protocol detail is our note), with new client test code.
- [15:47] Concern raised in the past: fixes landing in LTS while the same holes stay open in stable. LTS has no point releases, which limits coordination, but they now push the same fixes through stable and oldstable proposed-updates, for more than a dozen packages (Samba via a DSA, libde265 [heard as "lib DE 256"; UNCERTAIN], others).
- [18:04] They help maintainers package, in unstable, the upstream branch that has the longest upstream support, so later LTS work is easier. They port tests written for LTS back into the package in unstable.
- [20:27] Santiago: LTS people fixed Salsa CI issues, documented corner cases in Debian version numbers, pushed upstream on FreeImage (an image library with an unresponsive upstream), and asked CVE issuers (CNAs such as Red Hat; MITRE) to assign missing CVEs and remove duplicate or bogus ones.
- [23:40] Samba: a contract with Catalyst (a company) is meant to give the bookworm Samba version the full five years of support. They note that for older releases, security support for Samba's Active Directory domain controller had been dropped.
- [22:35] MariaDB: many of its CVEs are handled by Oracle, who are unclear about where each issue is and how to fix it, so the team contacted both the MariaDB company and foundation. That collaboration was still undecided at talk time.
- [25:59] Q&A: orphaned packages like sendmail worked fine via the QA team on Salsa. Packages on Salsa with autopkgtests and DEP-14 layout make outside help much easier.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Write down our base support window: trixie gets regular security support then LTS, up to five years after release; plan the next-major move before that ends (our note on exact dates: check Debian's LTS page) | Take | Release plan, docs/leap | The talk confirms the five-year LTS promise per release |
| Own security updates for Go programs we ship (k3s, NATS, Headscale, our daemon): scan them with a Go-aware tool and rebuild on CVEs (our note) | Take | CVE gate (Trivy), image build, Market | Speakers say Debian's security team generally skips static Go/Rust updates |
| Prefer Debian packages that have autopkgtests; add autopkgtests to our own .debs (our note) | Adapt | Own .deb packages, QEMU test battery | LTS relies on these tests to catch regressions from security patches |
| Keep our packaging repos in a DEP-14-style branch layout if we package for Debian (our note) | Adapt | Own .deb packages | Speakers say it makes outside help and shared CI much easier |
| When a CVE fix lands, expect regressions (as with Rapid Reset and Apache 2); keep the RAUC health-checked rollback as the safety net (our note) | Take | Updates, RAUC A/B | Upstream rushed fixes broke things in the talk's examples |
| Treat orphaned Debian packages in our image as a risk; flag any package with no maintainer (our note) | Adapt | SBOM, package list review | sendmail was found orphaned only by chance |
| Freexian paid LTS and vendor contracts (like Catalyst for Samba) | Watch | Long-term support planning | A possible route if we ever need support beyond what Debian gives |

## Debian packages, tools and commands named
- Debian LTS — five-year security support effort — Debian project, funded through Freexian.
- Debian security tracker — CVE tracking site — Debian infrastructure.
- autopkgtest — tests run against installed packages — Debian tool (heard as "auto package tests").
- Salsa CI — shared CI for Debian packages — Debian project.
- DEP-14 — recommended Git layout for packaging repos — Debian proposal (heard as "depth 14" / "deep 14").
- sendmail — mail server — in Debian, said to be orphaned.
- apache2 — web server — in Debian.
- samba — Windows file sharing and domain controller — in Debian.
- mariadb — database server — in Debian.
- postgresql — database server — in Debian.
- curl — URL transfer tool and library — in Debian.
- tomcat — Java web server, several versions — in Debian (Rapid Reset fixes).
- libde265 — video decoder library (heard as "lib DE 256"; UNCERTAIN) — in Debian.
- FreeImage — image library — in Debian (as freeimage; our naming).
- Puma — Ruby web server — mentioned for autopkgtest fixes in sid.
- Ruby — mentioned as a long-term collaboration.
- RADIUS — network login protocol hit by "Blast RADIUS" (package not named in the talk).

## Open questions and things to verify
- Santiago's surname is not stated in the talk.
- "Ruka" is probably a Debian contributor's nickname; later "Bastien" is named; we did not confirm these are the same person (UNCERTAIN).
- The "Marcus Koskany" credited for Rapid Reset work is probably a misheard spelling (UNCERTAIN).
- The talk does not give trixie's LTS end date; check Debian's LTS page before writing any date into our plans.
- Whether new tooling for Go/Rust security rebuilds was built after 2024 is not covered.
- The non-package time share is given as 25% for LTS work and 20% for Freexian collaborators' free choice; the speaker corrects himself, so read these as approximate.
- (our note) Debian's Built-Using field records which Go libraries were copied into a binary; check whether it helps our CVE gate find affected Go packages.

## One line from the talk
"We generally don't do updates for these" (the security team on static Go and Rust, as reported by the speaker).
