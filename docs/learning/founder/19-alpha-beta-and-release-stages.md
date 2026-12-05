<!-- SPDX-License-Identifier: Apache-2.0 -->
# Alpha, beta and the other release stages: what they mean for OneMind

**Asked by:** the founder, 2026-12-05 ("difference between an alpha, beta, and anything else it falls under"; "save this in repo also for founder folder for my education").
**Status:** founder-requested learning entry. It reopens no decision. How builds move between update channels is in [18, release channels](18-release-channels.md). How work is tested and released from the alpha on is in [docs/leap/PIPELINE.md](../../leap/PIPELINE.md), and the order of work in [docs/leap/ROADMAP.md](../../leap/ROADMAP.md).

---

## 1. The short version
Release stages say **how ready the software is** and **who may use it**. They are a promise to the people running it: an alpha promises little, a stable release promises a lot.

## 2. The stages

| Stage | What it means | Who uses it | OneMind |
|---|---|---|---|
| **Pre-alpha / dev builds** | Features still being built; breaks often | Only the builders | Where OneMind was until December 2026: the CI images built from `main` |
| **Alpha** | The main features exist and work end to end, but bugs are expected and things may still change | The makers, on their own devices | **Now:** `v0.1.0-alpha` on the founder's Dell, the R530 lab VM, the S24 phone and the Mac desktop app |
| **Beta** | Feature-complete for this version; the work is fixing bugs, not adding features | Outside testers who accept some risk. A *closed* beta is invited people; an *open* beta is anyone | After the founder's 7-day live week and an outside security review: a few trusted people on their own hardware |
| **Release candidate (RC)** | "We believe this is the final version." It ships unless a serious bug turns up | A wider group of testers | The last check before 1.0: signed releases, update and rollback proven on real hardware |
| **Stable / GA / 1.0** | Officially released and supported; updates must not break people | Everyone | OneMind 1.0 |
| **LTS (long-term support)** | A stable version that gets only security fixes for years, no new features | People who want "set and forget" (businesses, industrial sites) | Later, for example an industrial line (the RHEL-family bootc plan for year 2) |

GA stands for "general availability".

## 3. Other words you will hear
- **Nightly or canary build:** an automatic build made every day (or on every change) for people who want the newest code and accept breakage. OneMind's CI images are this. "Canary" comes from the canary in a coal mine: the first to notice trouble.
- **Preview:** a softer word some companies use instead of beta.
- **Dogfooding:** the makers using their own product every day. OneMind's alpha is exactly this: the founder runs it as their own deployment.
- **Soak:** time a build spends running on real machines before it is promoted to the next stage or channel.
- **Feature freeze:** no new features for this version; only fixes. New features wait for the next version.

## 4. Version numbers
OneMind follows semantic versioning (semver): `MAJOR.MINOR.PATCH`, plus a stage label.
- `0.x.y` means "not stable yet; things may change between versions".
- `1.0.0` means "stable; we keep compatibility, and breaking changes need a new major version".
- The path: `0.1.0-alpha` → `0.1.0-beta.1`, `0.1.0-beta.2`, ... → `0.1.0-rc.1` → ... → `1.0.0`. The number after `beta.` or `rc.` counts the attempts.

## 5. What moves OneMind from alpha to beta
1. The founder's 7-day live week passes on the Dell with no serious bugs.
2. Updates and rollbacks work on the Dell without reflashing (signed RAUC A/B updates, health-gated rollback).
3. An outside human security review of sign-in, keys and approvals. Until then everything security-critical is AI-written and AI-reviewed.
4. A feature freeze for that version.

## 6. Stages versus channels
They are related but not the same:
- A **stage** is a label on a *version* (this version is an alpha).
- A **channel** is a *stream of updates* a box follows (this box follows the security channel). Lesson 18 explains the channels: one pipeline builds and signs, and the other channels receive the same bytes by promotion.
A beta version, for example, would be published to a channel that beta testers' boxes follow, while the founder's boxes may follow an earlier channel that gets each build first.
