<!-- SPDX-License-Identifier: Apache-2.0 -->
# Chatting with ftpmasters

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=9YDdoFAQI1g |
| Event and speaker | The archive link in the transcript header points to DebConf23; the speaker mentions India (the sentence is garbled). He is introduced only as Andreas, known for the Debian Med team. No ftpmaster took part. |
| Length | 44 minutes |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — Debian-internal process debate; two useful side lessons about licence files and about not depending on Debian's entry queue |

## The answer first

This is one developer's case that Debian's entry check for new packages is too strict about licence paperwork and too slow. The ftpmasters (the small team that approves every new package) were invited but did not answer, so nothing was decided.

For OneMind two things matter. First, new software can wait months or longer before it enters Debian, so anything we need quickly must ship from our own package repository. Second, the per-package licence file that this talk calls unread is exactly what our licence gate reads, so the ftpmasters' strictness is the reason that gate can work. The useful action: hold our own packages to the same standard.

## What the talk says

- [00:24] The speaker wanted a friendly talk with the ftpmasters. None were in the room; he had told them by email and chat and hoped they watched remotely.
- [01:34] He stresses their work is hard and thankless: reading licence statements file by file. Without them no package enters Debian. He asks everyone to thank them in emails.
- [03:52] Why he cares: in science software Debian competes with Conda (another way to distribute software), which is faster. In February 2022 he proposed changes to the NEW queue (the waiting list for packages that are new or add a new binary package name); a news site reported it, but nothing changed.
- [05:35] Ways to reach ftpmasters are all one-way or unreliable: the busy developers' mailing list, chat, replying to the automatic "your package is in NEW" email (which sometimes speeds things up), and the reject email.
- [08:44] From one ftpmaster's blog: he accepts roughly 100 to 400 packages a month, and he slows down packages from people who expect him to fix their licence files for them.
- [10:52] Two kinds of reject: real catches (for example a non-free binary file left in the source), and rejects over details that, in the speaker's view, do not help users. He guesses the ftpmasters' tool only offers accept or reject.
- [12:28] His proposal: a middle option — accept the package and file a release-critical bug (a bug that keeps the package out of the stable release until fixed). The problem is then public, others can help, the package does not queue again, and people can build against a new library version meanwhile. He notes the rule text on listing every copyright was last revised in 2008.
- [14:12] Cases he would handle this way: all code is free but one file's licence is not listed; "GPL 3" written where "GPL 2 or later" was right; a person's name beside a company; a few copyright holders missing; files in the wrong folder; a missing README.source; a library that only changed its binary name (a "soname bump", a version change in a shared library's name).
- [18:54] Example: a test file contained the word "MIT" in a metadata field while the project was GPL. It was rejected as an unlisted licence. After months, upstream said it was only a string and changed it.
- [21:06] More examples: a reject for writing "GPL 3" where the file said version 2 or later; public-domain and "Unlicense" helper files not listed; netpbm, where his rewritten licence file was rejected three times and accepted eight months later while the old, worse package stayed in Debian.
- [24:44] An R package where the accepted fix dropped two individual authors and kept only the company. A much-needed package rejected first because fonts were in the wrong folder (once he explained the urgency, the ftpmasters acted fast). A COVID-related package that took a year and a half (he says two of those rejects were his own fault).
- [27:17] Two ideas from a Debian ideas tracker: packages already in Debian that return to NEW should get a technical check only; and Debian could take legal advice and do a risk-based assessment. A lawyer he spoke to suggested that. He sees no sign ftpmasters noticed either.
- [31:43] A remote question about compiled libraries: a soname change means a new binary package name, which forces NEW. He thinks the technical check there is valuable.
- [33:24] He quotes a mailing-list view that debian/copyright does several jobs at once (tells users restrictions, declares the package meets the Debian Free Software Guidelines) and is rarely read. He found no users who knew the file is installed with each package. The policy itself should be discussed.
- [35:58] His tips: copy every reject and reply to the package's ITP bug ("intent to package", the public note that you are working on it) so there is a record. He asked for exact file-and-line pointers in rejects; the answer was that packagers should search and learn.
- [38:14] Audience: the Boost maintainers generate their copyright file with their own tool; it is almost 50,000 lines. Tools named: licensecheck, and license-reconcile (said to be unmaintained). Suggestions: raise it with the project leader and use CI for licence checks.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Never make a release depend on a package entering Debian's NEW queue; ship it from our own signed package repository first | Take | Our .deb packages, kits, release planning | The talk shows waits of months to a year and a half. Debian-native first still holds: use what is already in Debian 13. |
| Write a machine-readable debian/copyright (the DEP-5 format) for every package we build, listing every licence found in the source | Take | Our .deb packages, licence tracking | Our licence gate reads these files from installed packages. Our own packages must pass the same gate. (our note) |
| Scan our own sources and vendored code with licensecheck in CI to draft and check those files | Adapt | CI, licence tracking, SBOM | Named in the talk as the working tool. Cheap to run; catches the "one file under another licence" case. (our note) Check it is in Debian 13. |
| Treat Debian's licence strictness as an asset in our docs: packages from Debian main were reviewed file by file | Take | Licence tracking (DFSG, AGPL flags), SBOM | (our note) That review is why we can trust per-package licence data for main. Non-free firmware and our own code get no such review, so we must do it. |
| Follow whether Debian changes the NEW process | Watch | Upstreaming plans | Matters only if we later submit OneMind packages to Debian. |
| The accept-plus-bug proposal itself | Not for us | none | Debian-internal process; no effect on what we build. |

## Debian packages, tools and commands named

- NEW queue — Debian's review queue for new packages and new binary names — a Debian process.
- debian/copyright (machine-readable format) — per-package licence and copyright file, installed under the package's doc folder — Debian standard.
- README.source — note explaining unusual source contents — Debian convention.
- ITP bug — public "intent to package" report — Debian process.
- licensecheck — scans source files for licence statements — named by the audience; not stated whether in Debian.
- license-reconcile — compared the copyright file with the source; said to be unmaintained (UNCERTAIN name).
- grep, sed — text tools the speaker uses to find licence lines.
- netpbm — image conversion tools — in Debian (the speaker took over its maintenance).
- Boost — C++ libraries — in Debian; copyright file is generated.
- Conda / Bioconda — a rival packaging system for science software — not Debian.

## Open questions and things to verify

- The talk is one side only; the ftpmasters did not respond. Their reasons (legal exposure, limited people) are not heard here.
- Names are from speech-to-text: "Torsten Alterholz" is likely Thorsten Alteholz; "Scott Kitterman" and "Praveen" appear; treat spellings as UNCERTAIN. The speaker's surname is never said.
- The first example package name was heard as "BIOSI" — UNCERTAIN. The R package author and company names are garbled.
- Has the NEW process changed since 2023 (for example a lighter path for soname bumps)? Not known from the talk.
- (our note) Verify that every package we build ourselves carries a copyright file our licence gate can parse, and what the gate does when the file is missing.

## One line from the talk

"It's basically write only information."
