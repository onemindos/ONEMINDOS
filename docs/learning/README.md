<!-- SPDX-License-Identifier: Apache-2.0 -->
# Learning track

Plain-English lessons for Zeus, who is learning OS engineering while building OneMind OS. Each lesson defines its terms, links to the code or evidence it describes, and ends with questions to check yourself. Lessons 07–16 also have "Try it" steps you can run on a Mac.

## Foundations: choosing the base (2026-11-10 to 2026-11-11)
| # | Lesson |
|---|---|
| 01 | [The big four Linux bases](01-linux-bases.md) |
| 02 | [Omarchy, and where it fits](02-omarchy.md) |
| 03 | [Debian vs Ubuntu vs bootc](03-base-os-debian-vs-ubuntu.md) |
| 04 | [Install modes and running in the cloud](04-install-modes-and-cloud.md) |
| 05 | [The official route; why not Fedora or Arch](05-official-route-and-why-not-fedora-arch.md) |
| 06 | [Image building on our hardware](06-image-building-on-our-hardware.md) |

## What we built in the first build week (2026-11-12)
Read in order: each builds on the one before.

| # | Lesson | On `main`? |
|---|---|---|
| 07 | [The image, A/B updates and the health gate](07-image-ab-updates-health-gate.md) | yes, battery-tested in QEMU |
| 08 | [From a Debian fix to your box: security pipeline and TUF](08-security-pipeline-and-tuf.md) | yes; publishing waits for the founder's keys |
| 09 | [The gateway: approvals, agents and MCP](09-gateway-approvals-agents-mcp.md) | yes |
| 10 | [App pipeline, scan gate and install sandbox](10-app-pipeline-scan-gate-sandbox.md) | yes; the install sandbox is on `main` (PR #40), the host firewall part is still open |
| 10b | [The app pipeline: apps that keep themselves up to date](app-pipeline.md) (daily refresh, version policy, `app-broken` issues, catalogue cadence, how to add an app; 2026-12-06) | in review (alpha) |
| 11 | [The mesh: Headscale, DERP, NATS leaves and the FB-3 lab](11-mesh-headscale-derp-nats-leaf.md) | design, lab and tested parts; `onemind mesh status` and `onemindd mesh` are wired, the gateway side is not |
| 12 | [Backups and restore](12-backups-and-restore.md) | backup agent runs in `onemindd` when its settings file exists; nothing installs one yet |
| 13 | [Identity and passkeys](13-identity-and-passkeys.md) | contract and code on `main` (PR #41); browser sign-in needs HTTPS or localhost |
| 14 | [Notifications and alerts](14-notifications.md) | event plumbing, contract and notifier on `main` (PR #44) |
| 15 | [The design system and the dashboard](15-design-system-and-dashboard.md) | yes |
| 16 | [Secure Boot and the chain of trust](founder/16-secure-boot-and-the-chain-of-trust.md) (what Secure Boot, UKIs, the TPM and PCRs are; the stolen-box test; the two boot routes; what the full path needs; the founder's schedule call; the other links in the chain; 2026-12-02) |
| 17 | [The OS engineering standard](founder/17-the-os-engineering-standard.md) (what a production appliance OS must have, 30 rows marked have, partly or gap with file evidence and when each is fixed; HAOS, Fedora CoreOS and Ubuntu Core compared; gaps with no plan; ten rules of thumb; the release readiness checklist; 2026-12-02) |
| 16 | [How we test](16-testing-strategy.md) | unit to system tests yes; fuzz, property and browser e2e not yet |

## Robotics: documented target, not shipped support (2026-11-14)

| # | Lesson |
|---|---|
| 17 | [Robotics as first-class citizens: Debian/Ubuntu qualification and the autonomy boundary](17-robotics-first-class-citizens.md) |

## Founder notes (2026-11-14 onward)
Short answers to founder questions, saved so they are not lost in chat. Folder: [`founder/`](founder/).

| # | Note |
|---|---|
| 01 | [What "onemindd" means, and why GitHub Free is enough for now](founder/01-daemons-and-the-github-plan.md) |
| 02 | [Inside the umbrelOS 2.0.1 images](founder/02-umbrelos-image-teardown.md) |
| 03 | [Olares, Project NOMAD, k3s vs Docker, and where OneMind goes next](founder/03-competitors-and-where-we-go.md) |
| 04 | [Before the big build: code check, process fixes, seeing the OS, open decisions](founder/04-before-the-big-build.md) |
| 05 | [Decision briefs, week of 2026-11-16: Z-41, signing keys, hardware, scoring rules, bootc Pi test, VMs/terminal/Tor](founder/05-decision-briefs-nov-2026.md) |
| 06 | [The test lab, machine by machine: R530 + Proxmox, which box tests what, what to sell](founder/06-test-lab-hardware.md) |
| 07 | [Kanidm and single sign-on: what it is, is it the right pick, and F-34](founder/07-kanidm-and-single-sign-on.md) |
| 08 | [How the OneMind image works, and how open it should be](founder/08-how-the-onemind-image-works.html) (web page with diagrams: the disk, boot, read-only root, A/B updates, what ships, firmware and openness; facts checked 2026-11-21; open it in a browser) |
| 09 | [Why our own OS: distro vs image, bootc, Buildroot, Rugix vs RAUC, k3s, phones, desktop, the gateway](founder/09-why-our-own-os.md) |
| 10 | [Real paths for C2 and physical AI: go-box, site ops, fabric, greenhouse, vision AI, drones, robots](founder/10-c2-and-physical-ai-paths.md) |
| 11 | [JADC2 and OneMind: sense, make sense, act; the data fabric; what to adopt and where we differ](founder/11-jadc2-and-onemind.md) |
| 12 | [Clock, Secure Boot, disk and admin tools, and the `onemind` CLI](founder/12-clock-secure-boot-tools-and-the-cli.md) (Step 2 of the stable-and-live sprint, 2026-11-25) |
| 13 | [The key ceremony, explained for a first-time OS builder](founder/13-the-key-ceremony-explained.md) (what the root keys do, why the owner holds them, YubiKeys vs USB sticks, is it required; 2026-11-25) |
| 14 | [OneMind's own apps](founder/14-onemind-internal-apps.html) (web page: every built-in, built and planned app by state; built-in vs Market vs custom apps; how AI agents reach them; what to build next; 2026-11-26; open it in a browser) |
| 15 | [One app on every device, own vs borrow, and the 3D map](founder/15-one-app-own-vs-borrow-and-3d-maps.md) (issues #1234, #1235; three shells + server-driven screens #641/#642 instead of an app per feature; own the experience, borrow the engine; MapLibre 2D, Cesium outdoor 3D, three.js indoor; 2026-11-26) |
| 18 | [Release channels: one pipeline builds, channels promote the same bytes](founder/18-release-channels.md) (founder decision 2026-12-02; dev, security, beta, stable; what promote does; version names; where each image comes from; rollback of a bad promotion; open decisions) |
| 19 | [Alpha, beta and the other release stages](founder/19-alpha-beta-and-release-stages.md) (founder question 2026-12-05; pre-alpha to LTS, what each promises and who uses it; version numbers; what moves OneMind from alpha to beta; stages versus channels) |
| 20 | [Many images, one fix, and updates that never break a box](founder/20-many-images-one-fix-and-safe-updates.md) (founder question 2026-12-06; shared code vs board layers; a lab ring per board; what ships in the image vs the data disk vs content packs; which update protections exist today and which gaps remain) |

Also from founder questions: [The lab live loop: dashboard dev server against the lab box, the gateway and daemon from a checkout without an image build, the phone app in dev mode](lab-live-loop.md) (2026-12-06).

How a part works: [How a download reaches your Files: whose it is, what is held and what is not](downloads.md) (WO-98, #693).

How the parts work: [How a built-in app keeps your items: versions, order, recently deleted and bringing back](built-in-app-items.md) (WO-103, 2026-12-25).

How a part works: ["OneMind is starting": how the box's screen gets from the waiting page to the dashboard](starting-page.md) (WO-135, 2026-12-25).

How a part works: [The bar on the box's own screen: who draws it, how a panel opens over a program, and what it shows when something is missing](box-bar.md) (2026-12-31).

Also from founder questions: [The Mac NATS leaf, retired 2026-12-21: what ran, the lessons and how to rebuild it](mac-nats-leaf-retired.md) (feeds #2488).

Also from founder questions: [First Android build: the app live on a real phone, why the nightly APK crashed and how to build, install and connect it](android-first-build.md) (2026-11-26).

Also from founder questions: [umbrelOS screens and OneMind: what we have, what is built, what is missing](umbrelos-screen-gaps.md) (2026-11-20).

The "On `main`?" column was checked on 2026-11-12. The leap's live state is in [`docs/leap/STATUS.md`](../leap/STATUS.md).
