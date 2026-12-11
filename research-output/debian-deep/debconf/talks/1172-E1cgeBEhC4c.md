<!-- SPDX-License-Identifier: Apache-2.0 -->
# The distro as a middleman: HPE's Debian derivative two years later

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=E1cgeBEhC4c |
| Event and speaker | DebConf16, per the archive link in the transcript header. The speaker is thanked as "Tim" (surname not stated) from the HPE Linux team. An HPE colleague in the audience, heard as "Biddle" or "BDL" (possibly Bdale Garbee, UNCERTAIN), adds long answers. |
| Length | 35 minutes |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — little technical detail, but a clear playbook for running a small Debian derivative and explaining its value |

## The answer first

HPE ran an internal Debian derivative (HPE Linux, based on Debian 8 "jessie") for its products. Two years in, it became the company-wide standard for embedded Linux, replacing 11 to 14 different distributions. The talk is about how they kept it close to Debian and how they justified the team to management.

For OneMind the useful lessons are about practice, not code: treat every package we add on top of Debian as temporary and push to replace it with Debian's own; release on a fixed rhythm with a short freeze and a test window; and test on real hardware as well as virtual machines. The "middleman" framing also gives us plain words for what OneMind is worth to an owner.

## What the talk says

- [00:07] In 2015 HPE Linux (formerly "hLinux") was an internal distribution on Debian jessie with one internal customer, HPE Helion (an OpenStack cloud product). Kernels 3.14 then 4.1, with a qualification and performance test program.
- [00:49] "Foreign packages": packages not in jessie (new software, other versions, backported security fixes) added on top, always meant to be temporary and replaced by Debian versions when possible.
- [01:54] In 2016: still jessie-based, moving to a 4.4 kernel, about six internal customers, some foreign packages replaced, and jessie-backports (newer packages rebuilt for the stable release) now used to get newer versions.
- [03:19] The CTO made HPE Linux a technology standard: new products with embedded Linux must use it. Before, the company used roughly 11 to 14 distributions. Real-time and telecom products can ask for an exception.
- [05:44] Product lessons: Helion shipped 2.x and 3.0 on it. Moving teams from Ubuntu was a small step. Treat the first reference customer very well so they spread the word. Enterprise software on Debian works. A central place for docs, mailing lists and human contacts matters more than expected.
- [08:13] Community work: with Debian's Java team they replaced vendor-built Elasticsearch with a free Debian package; with the Go team, Docker 1.11.2 was uploaded to unstable. A colleague contributed to Secure Boot on arm64 and amd64 (heard as "FE Secure Boot", UNCERTAIN). Full arm64 archive rebuilds were done on their hardware, with bugs filed.
- [09:53] Community lessons: trust takes much longer than expected; you cannot dump work on a team. Getting staff to work in public is hard even with management's blessing.
- [11:05] Process: success brought no extra staff or money, so they improved process. A "baseline release" every four weeks: two weeks open for uploads, then a short freeze and two weeks of load and install testing.
- [12:22] Package acceptance tests run on every upload, stricter than Debian in some areas. They keep package metadata consistent for tracking. An internal security team works alongside Debian's security team with extra analysis tools.
- [13:07] Their own CI tests on bare metal on various hardware, and they were planning to support about three hypervisors.
- [13:39] Technical problems were easy; human process was hard and never finished.
- [14:51] The middleman idea: a middleman sits between two parties and makes their exchange cheaper, ideally adding more value than it takes (examples: eBay, Facebook, a doctor). Debian is a middleman between users, software, Debian developers and upstreams.
- [18:57] What HPE Linux adds inside HPE: one place for communication; it owns shared technical risk (no single product team owns the SCSI driver) and legal risk (licence compliance); it shares big costs such as government security certifications; it enforces standards (for example removing a bad CA certificate everywhere); and it takes hard, unpopular decisions (like a change of init system; heard as "unit systems", UNCERTAIN) for everyone.
- [24:06] Suggestion: use the same framing to explain Debian's value inside your own organisation. Ideas came from the book "The Middleman Economy" by Marina Krakovsky (heard as "Krakowski").
- [25:38] Q&A: all customers are internal; no plan to sell it, legal checks still open. The colleague explains HPE pushes hardware drivers upstream so any distribution works, certifies commercial distributions, and treats Debian as "works well" rather than formally supported. Customers on community distributions want confidence, not shrink-wrapped support contracts. Goal: a lightly branded subset of Debian with minimal difference; most people should just run Debian.
- [28:32] HPE states support in levels: a commercial distribution that went through rigorous testing and a support contract is called "supported"; community distributions such as Debian get broad testing and are not formally supported. Upstreaming hardware drivers to the kernel is what makes any distribution work (our note: a similar tier list would suit our hardware list).
- [33:22] Biggest frustration: poor documentation of Debian's archive and upload tooling, which is hard to reuse outside Debian. The talk ends with welcome for a new Debian developer from the team.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep a list of every package we add on top of Debian, each with a reason and an exit plan | Adapt | Our .deb repo, kits, SBOM | HPE's "foreign packages are temporary" rule matches our Debian-native-first house rule; a list makes it checkable. |
| Prefer trixie-backports over our own rebuilds when we need a newer version | Take | Image build, package sources | HPE moved to backports to shrink its own delta (our note: check backports' security support level first). |
| Fixed release rhythm: open window, short freeze, then install and load testing | Adapt | Release process, update channel | A four-week baseline gave HPE predictable releases with a small team. |
| Run acceptance checks on every package we publish (lintian, piuparts, autopkgtest; our note) | Adapt | CI for our .deb packages | HPE tests each upload, stricter than Debian. Catches bad packages before they reach a box. |
| Add real-board tests alongside QEMU (start with one x86 PC and one Raspberry Pi 5 in the lab) | Take | Testing, hardware lab | HPE tests bare metal plus hypervisors; we have no automated real-board tests yet. |
| Explain OneMind's value as a "middleman": we own shared risk, licence compliance, updates and hard defaults so owners do not have to | Take | Product story, docs | Gives plain words for a non-technical audience on why a curated box beats raw Debian. |
| Push fixes we need into Debian rather than carrying patches | Take | Packaging practice | HPE did this for Elasticsearch, Docker and Secure Boot work; it is the only way the delta shrinks. |

## Debian packages, tools and commands named

- Debian jessie — Debian 8, HPE Linux's base — Debian release.
- jessie-backports — newer packages for the stable release — Debian service.
- Linux kernel 3.14, 4.1, 4.4 — kernels used by HPE Linux — versions as stated.
- Elasticsearch — search engine; free package built with the Java team — talk says it is in Debian.
- Docker 1.11.2 — container engine; uploaded to unstable with the Go team — talk says in Debian unstable.
- Secure Boot (arm64, amd64) — signed boot chain work — exact package not clear, UNCERTAIN.
- OpenStack (HPE Helion) — cloud software used by the first customer — not stated as Debian.
- dput — package upload tool — mentioned in passing for acceptance tests.

## Open questions and things to verify

- The talk is from 2016. HPE Linux's later fate is not covered (our note: verify before citing HPE as a current example).
- What exact checks HPE's acceptance tests ran, and which CI system it used, is not stated.
- The Secure Boot contribution was garbled ("FE Secure Boot"). UNCERTAIN; it may refer to shim or EFI signing work.
- The audience speaker is heard as "Biddle"; possibly Bdale Garbee, but the talk does not say so. UNCERTAIN.
- Backports security coverage differs from the main archive (our note); check before relying on it for a box that updates rarely.

## One line from the talk

Technical problems "are actually pretty easy to solve"; human processes are the hard part.
