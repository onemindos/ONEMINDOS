<!-- SPDX-License-Identifier: Apache-2.0 -->
# Meet the ftpteam

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=FZ-axj5vuWs |
| Event and speaker | DebConf24 (from the archive link in the transcript header). Main speaker: Luke Faraone, an FTP master, the only one in the room. The Debian Project Leader takes part from the audience (not named in the room; the speaker refers to "Andreas"). A trainee heard as "Utkos" is present (UNCERTAIN). A remark from Ansgar is relayed from chat. |
| Length | 45 minutes |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — Debian-internal process talk; the lasting lessons for us are about how to run our own package and licence review without losing history |

## The answer first

The FTP team are the people who let new packages into Debian. This session shows, live, how one of them reviews a new package, and then the room discusses why the process is slow and how to fix it.

For OneMind this is background, not a build change. But we run our own gate for packages, kits and Market apps, and the talk is a clear list of what goes wrong in such a gate. The most useful thing: keep a permanent record of every review decision, and prefer "accept and file a blocking bug" over "reject and start again" when the fault is small.

## What the talk says

- [00:31] The session reuses some slides from an earlier talk by Andreas. Plan: the broken communication model, a live review of a package in "NEW" (the queue of packages waiting for first approval), then open discussion.
- [01:16] The team is five FTP masters, five assistants and two trainees. The masters are overloaded. There is no formal way for the team to decide things, so members avoid joining heated mailing-list threads because they do not know the team's view.
- [02:02] Debian is known for not having the newest software. The speaker asks whether the current process really serves the promise in Debian's Social Contract that users and free software come first.
- [02:42] Messages to the team can vanish. What works: replying to the email that says your package is in NEW, or replying to a rejection email. The shared team address lands in a folder the speaker does not read.
- [03:52] The core problem: review needs a lot of memory and the tools keep none. A rejected package is deleted from the server almost at once. When it is uploaded again, the reviewer's only history is their own inbox. There is no record of when a package last passed NEW, so a reviewer cannot just look at what changed.
- [05:23] Rejection emails are often not complete. A reviewer stops once enough copyright problems are found. The team believes it must delete rejected uploads for legal reasons; the speaker thinks most could legally be kept, and only truly non-distributable material must go.
- [07:25] The queue report showed 106 new source packages. Packages that sit for months tend to stay, because each reviewer assumes something must be wrong with them.
- [09:40] Live demo. The review tool is "dak" (the Debian Archive Kit, the software that runs the archive). It opens a terminal session with Midnight Commander (an old text-mode file manager) on the server. The reviewer checks the changelog, a lintian report (outdated, because the server runs Debian stable), and then reads through every file. First example: veristat, a small BPF tool with clear licence lines. It is accepted.
- [12:22] Second example: Blanket, a GTK program that plays relaxing sounds, with about twenty sound files under different licences. The reviewer checks binaries are sensible, the file layout follows the FHS (the standard for where files go), and each licence claim matches what can be verified online. One author name is too vague, and translators are not credited. Neither is bad enough to reject, so the reviewer sends a "prod" (a note by email to the maintainer).
- [14:17] Possible actions on a package: accept, reject, prod, or leave an internal note. [20:03] A note pushes the package to the bottom of the queue and blocks acceptance until removed; removing it erases it, so history is lost. [21:02] Nobody is building better tooling right now.
- [16:06] Quality checks seen along the way: image files are normally questioned if they are not the form a person would edit (screenshots are fine), and [35:11] the team also tries to stop packages whose program names are too generic, because renaming later is painful.
- [21:52] Asked what has changed since 2010, the speaker names one thing: Policy was loosened a little on what must be listed in the `debian/copyright` file.
- [23:00] The Project Leader proposes splitting the team in two: an archive team that maintains dak, and a NEW-review team (the names come up at [29:12]). Today dak maintenance rests on one person, which he calls a single point of failure.
- [24:37] Skills for dak: deep PostgreSQL knowledge. The archive's index of source packages (the Sources file) is the direct output of a 200-line database query. An audience member who ported dak from Python 2 to Python 3 says a local test setup written by Niels makes it much less scary than it looks.
- [30:43] The team's own guide tells reviewers they are the last line of defence against lawsuits, and that not processing is safer than letting something bad in. The speaker asks whether that standard is still right. The Project Leader asks what the real worst case is, since a bad package can be removed quickly.
- [32:33] Existing packages also go back through NEW when a library changes its "soname" (the version name other programs link against; heard as "Sonium"). The speaker says the value there is mostly catching gross mistakes such as an empty package. The Project Leader likes the second pair of eyes on the bump itself, but not a full repeat review.
- [35:29] Old legal advice says reviewers must not copy files off the server, because downloading would count as distribution. That is why review happens in a remote terminal. The Project Leader wants this advice refreshed.
- [37:47] A complaint from the Project Leader: an improved netpbm upload was rejected three times over three or four missing copyright lines, while the worse version stayed in Debian. Wish: "accept plus file a release-critical bug". [40:55] The speaker says that is already the intended practice when the same fault exists in the archive, but tooling makes it hard to check, and [42:05] the team has not agreed to make it the general rule. [42:56] Ansgar, relayed from chat, says the team agreed in principle to file more bugs instead of rejecting, and notes a technical snag: a bug cannot be filed against a package the bug tracker does not know yet.
- [44:05] The Project Leader offers to pay for a team sprint (a short in-person work meeting).

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep every review decision for a kit or Market app in a permanent record (issue or database row), including rejected submissions | Take | Market and kit review gate | The talk's main pain is lost history. (our note) Our reviews already live in pull requests and issues; keep it that way when outside publishers arrive. |
| For small faults, accept and open a blocking issue; reject only for real licence or safety problems | Adapt | Market and kit review gate; licence tracking | Avoids reviewing the same thing three times and keeps the better version shipping. |
| Give a complete list of problems in every rejection | Take | Market review; pull-request review | Partial rejections cause repeat rounds. |
| Check licence lines in the first lines of every file of third-party code we bundle, not just the top-level licence file | Adapt | Licence tracking (DFSG, AGPL flags); SBOM | That is how the Debian reviewer catches code copied in from elsewhere. (our note) Automate with a licence scanner, then spot-check by hand. |
| Do not let one person be the only one who can run the release or archive machinery | Take | Release pipeline, signing, package repository | The talk calls single-person dak maintenance a single point of failure. |
| Expect new packages to take weeks or months to enter Debian | Watch | Debian-native-first planning | If we want something packaged in Debian itself, the NEW queue is a delay we cannot control. |
| Running dak ourselves | Not for us | Our package repository | (our note) dak is built for the whole Debian archive; small repository tools are the right size for us. |

## Debian packages, tools and commands named

- dak — Debian Archive Kit, the archive management software; maintained on Salsa (Debian's GitLab) per the talk.
- mc (Midnight Commander) — text-mode file manager used for review; not stated whether packaged.
- tmux — terminal session tool the review opens in. UNCERTAIN: the transcript is garbled here.
- lintian — package checker; the copy on the review server is outdated.
- PostgreSQL — the database behind dak.
- veristat — BPF tool used as the first review example (new in the queue at the time).
- blanket — GTK ambient-sound program used as the second example.
- netpbm — image tool set cited in the rejection complaint (heard as "net ppm").
- BTS / debbugs — Debian's bug tracker.
- `debian/copyright`, `debian/changelog` — packaging files checked in review.

## Open questions and things to verify

- Whether the team split, the tooling work, the refreshed legal advice or the sprint happened after this session. The talk only records intentions.
- Whether "accept with a release-critical bug" became standard practice. The speaker says the team had not agreed.
- UNCERTAIN: the trainee's name ("Utkos"); the name of the Project Leader (inferred from references to "Andreas", never stated directly).
- UNCERTAIN: whether the terminal tool is tmux; the speech-to-text is unclear.
- The claim that reviewers may not download files rests on advice the room itself calls twenty or more years old.
- (our note) Check that our licence gate records who reviewed a bundled third-party component and when.

## One line from the talk

"Too much in Debian is cron-based." (Ansgar's chat remark, read out in the room)
