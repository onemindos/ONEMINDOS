<!-- SPDX-License-Identifier: Apache-2.0 -->
# Infrastructure as Code Meets Linux Distribution: Our Debian Derivative CI/CD Experience

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=pamQt72w9Bg |
| Event and speaker | A DebConf talk given the year after DebConf24 in Busan (the speaker says his project was announced there "last year"). Speaker: the principal architect for Wind River Linux and eLxr at Wind River; introduced as "Mark" and also as "Mike" (UNCERTAIN which is right). |
| Length | 45 min |
| Area | build |
| Transcript source | YouTube auto-captions (errors in names and terms are possible) |
| Worth for OneMind | 4 — a company doing almost exactly our job (a small Debian derivative, about 100 own packages, images built and tested in CI) shows its pipeline and its honest to-do list. |

## The answer first

eLxr is a Debian derivative from Wind River that changes only about 100 packages and takes the rest from Debian unchanged. Everything, including the servers, is described in files in git and built by pipelines. For OneMind the most useful lesson is the release gate: every nightly image is tested automatically, the test report sits next to that exact build, and publishing is one manual button; the team reads the report and decides whether any failure is serious enough to hold the image back. We should also copy the rule that the tool that fills the package repository is treated as dangerous and gets its own tests and snapshots.

## What the talk says

- [01:02] The speaker works at Wind River, known for the VxWorks real-time system and long involved in the Yocto Project (a tool that builds an embedded Linux from source), Zephyr and StarlingX.
- [03:51] eLxr was announced at DebConf24. It is a "derivative": a distribution made from Debian with some changed packages. The aim is one system from small edge devices to data-centre servers ("edge to core").
- [04:43] Why a derivative and not a Debian "blend" (a flavour that lives fully inside Debian): mainly the kernel, and vendor software for chips (NXP, TI) that conflicts when packaged side by side. A derivative also has to own its build system and tools.
- [05:34] The project rule: everything is automated unless someone proves it cannot be.
- [06:00] Reasons given for CI/CD (continuous integration and delivery: machines build and test every change): big outages from badly tested updates, knowledge that leaves with people, fewer chances for one bad actor, a full history in git, infrastructure that can be rebuilt by copying, one common way of working for developers and testers.
- [10:45] The costs: people resist change, it needs up-front work, it needs skills, and it needs tools you must host or pay for. One lesson: do not tie tool packaging and image building into one pipeline, or changing a tool forces an image rebuild.
- [13:23] All of eLxr runs in AWS. The servers are described in OpenTofu files (infrastructure as code: a text description that a tool turns into running servers), so the whole setup can be rebuilt from a git repository. Most compute is throw-away; only data is backed up.
- [14:30] Pieces: a website and a package search behind a content network, a package mirror served by aptly (a tool that manages a Debian package repository) with storage in S3, a download bucket, and build runners that start for one job and shut down. They build for amd64 and arm64.
- [15:46] Only about 100 packages are their own: branding (for example base-files) and specific needs. The goal is to keep that number small and send useful changes back to Debian.
- [18:02] Package builds use a lightly changed copy of the Salsa CI pipeline (Debian's standard package test pipeline). Their changes limit builds to amd64 and arm64 and, for now, to Debian stable (testing was to be added soon, ahead of the trixie release). They added a job that publishes a package straight into the real repository when build and tests pass.
- [19:35] Installer ISOs are built with debian-cd. It expects a full Debian mirror on the same machine, so they mirror only the packages debian-cd needs, using reprepro with a package filter (the filter tool name was unclear). A 1 GB artefact limit on hosted GitLab forces separate storage for big images.
- [22:11] Every built image is tested in QEMU (a PC emulator) through LAVA (a system that runs tests on machines or emulators). Real boards are planned. For boards that boot from SD cards he points to an SD-card switch device made by a German firm, which lets a test machine write the card and then hand it to the board. The open problem is sharing lab boards between automation and developers.
- [24:14] Testing right after the build lets them hold back publication when failures are found. Reports are stored next to each build, in JUnit format shown with Allure (a test report viewer). The team judges whether a failure matters enough to stop a release; moving a nightly image to "published" is a manual trigger. In the demo one network test was failing, so he did not press it.
- [27:11] A nightly "mirroring" job copies Debian packages into their repository. It is about 800 lines of Python with tests, and still frightening to change, because one mistake can wipe the repository and restoring from a snapshot is slow.
- [28:47] To-do list: automatic rebasing onto new Debian versions that opens merge requests, hardware lab booking shared by people and automation, private key management, monitoring of their own infrastructure, mixing cloud and donated local machines, and AI help with the CVE workload.
- [34:19] Q&A: their image tool builds from a manifest listing only the wanted packages and can produce an OSTree-based image for devices. The open project follows Debian's support period; the paid version promises ten years. Most tests are public; two repositories (infrastructure and one test project) stay private until keys are cleaned out. One audience member's team uses labgrid and another raises it; an audience member from the Civil Infrastructure Platform says they mostly use USB emulation instead of an SD switch, and that no open-source tool for booking lab devices is known to him.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep the test report with each image build and make "publish" a separate manual step taken only after a person has read the report | Take | CI image workflow, RAUC bundle release, TUF signing | Matches our rule that a human approves. The report beside the build is the proof for the signing ceremony. (our note) We already gate on QEMU batteries T1-T5; check that the promote step is separate and manual. |
| Emit JUnit files from the boot batteries and show them in one report | Adapt | test/qemu batteries, GitHub Actions | A common format lets a person and a later tool read the same results. (our note) |
| Treat our package-repository tooling as high risk: tests, a dry-run mode, and a snapshot before each publish | Take | Our .deb repository and offline packs (the plans name aptly and reprepro) | Their 800-line mirror tool can erase the repository in one mistake. Ours could too. |
| Keep our own package count small and track the difference from Debian | Take | Our .deb packages, "Debian native first" rule | They hold at about 100 packages and send changes upstream; this keeps yearly rebases cheap. We already follow this rule. |
| Describe runners and lab VMs as code so they can be rebuilt from git | Adapt | Self-hosted runners, R530 lab VMs, droplets | We have already lost machines once. OpenTofu is the tool they use; (our note) check whether it is packaged in Debian 13 before choosing it. |
| Separate pipelines for tools and for images | Take | CI layout | Changing a build tool should not force a full image rebuild. |
| SD-card switch plus LAVA or labgrid for real boards | Watch | Future Raspberry Pi 5 and Jetson lab | We have no real-board tests yet. This is the known route when we start. See the labgrid talk (n=50). |
| Hosting everything on AWS services | Not for us | Infrastructure | Our ownership rule prefers our own machines; their design depends on one cloud. |

## Debian packages, tools and commands named

- debian-cd — the tool that builds Debian's installer ISO images — a Debian project tool; the talk does not say how it is packaged.
- reprepro — makes and mirrors Debian package repositories — used by them; packaging status not stated.
- aptly — package repository manager, here with an S3 backend — used by them; packaging status not stated.
- Salsa CI pipeline — Debian's shared package build-and-test pipeline on GitLab — a Debian team project.
- LAVA — runs automated tests on boards and emulators — status in Debian not stated.
- labgrid — a library for controlling boards in a test lab, raised in the questions — status not stated in this talk.
- QEMU — machine emulator used for all their image tests today — status not stated.
- OpenTofu — open tool that builds infrastructure from text files — status not stated.
- OSTree — a way to ship a whole system tree as an update — status not stated.
- base-files — Debian package holding release names and branding text — in Debian; they patch it.
- JUnit, Allure — test result format and report viewer — status not stated.
- GitLab runners — machines that execute pipeline jobs — status not stated.
- Yocto Project, Zephyr, StarlingX, VxWorks — other systems the company works on — not Debian.

## Open questions and things to verify

- The speaker's first name is heard two ways in the introduction (UNCERTAIN). The project name appears as "Elixir" in the captions; the Wind River project is written eLxr (our note).
- The package filter used with reprepro was not heard clearly (UNCERTAIN). (our note) reprepro has a built-in filter list feature; that may be what was meant.
- The SD-card switch maker is heard as "Linux Automation" and is linked by an audience member to Pengutronix (UNCERTAIN spelling).
- The claim that one large vendor has 60 people on CVE work is given as hearsay by the speaker; do not repeat it as fact.
- They said testing for trixie would start "very soon"; the state today should be checked on the project's site.
- Whether the lab booking software they hope to open-source was ever published is unknown.
- (our note) Does our own release flow keep the test report with the bundle that is signed? Worth a quick check before the first signed release.

## One line from the talk

"everything must be automated unless you can prove it to me that that's impossible"
