<!-- SPDX-License-Identifier: Apache-2.0 -->
# PyPI Security: Past, Present & Future

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=g2f-MgPd5wM |
| Event and speaker | MiniDebConf Toulouse 2024 (from the archive link in the transcript header; the host also mentions Capitole du Libre). Speaker introduced by a name heard as "Salvo Thomas Selye" (UNCERTAIN spelling), a Debian packager since 2009 who works with Python and security. |
| Length | 30 |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — an opinionated, partly joking talk, but it names real supply-chain attacks that match risks in our Python gateway and self-hosted CI |

## The answer first
The speaker argues that PyPI (the public Python package index) has added lots of login security but still checks nothing about the code itself, and its builds are not reproducible. He prefers Debian packages for that reason. For OneMind the useful part is the list of real attacks: a self-hosted CI runner abused through a pull request, and a public package with the same name as a private one. The single most useful thing: keep our self-hosted runners closed to outside pull requests, and keep installing Python dependencies only from pinned, hash-checked sources (we already do both; keep it that way and prefer Debian python3-* packages where they exist).

## What the talk says
- [00:56] The speaker calls himself opinionated and a "troll" and invites disagreement. At [02:14] he says his first Debian package dates from 2009 and he works with Python partly for his job.
- [03:23] When he started with Python he only knew Debian as a source of software; for a missing library he packaged it for Debian himself.
- [04:19] At a job, servers downloaded everything from PyPI on every autoscaling boot, taking about 30 minutes. He moved them to Debian packages. A side benefit: their cloud image needed no extra licence paperwork because everything came from the distribution.
- [05:41] Before 2018 PyPI let authors upload PGP signatures and publish a public key, but clients checked nothing (only the short key ID was looked at, by his account). The rewritten PyPI hid signatures and dropped the public keys, which broke any tool that checked them.
- [07:33] PyPI later made two-factor authentication (2FA, a second proof of identity beyond a password) compulsory for "critical" projects, chosen by download counts.
- [08:26] To show download counts are meaningless, he built a tool that faked about 15 million downloads in some 20 minutes from a home line, using HTTP range requests (asking for only one byte). PyPI threatened a ban; the tool now lives on Codeberg.
- [11:37] Other popularity signals can be gamed too: commit counts, bought GitHub stars from fake accounts, and reverse-dependency counts that he found unreliable.
- [14:30] His own library became "critical" anyway. PyPI gave out hardware USB security keys (he believes Google paid). He found them awkward; Firejail (a Linux sandbox) blocked USB until he changed its rules.
- [16:52] Phone authenticator apps and printed recovery codes have their own risks. Account recovery by PyPI staff takes one to four months by his reading of public issues, and a lost account leaves the project stuck forever.
- [19:47] In practice uploads use an API token saved in a file, not the hardware key. Best practice (a broad token, then a narrower per-project one) is, he suspects, rarely followed.
- [20:43] He says PGP signatures have been discarded since "May 23" (likely May 2023). "Trusted publishers" let a project upload straight from GitHub CI without a stored token.
- [21:30] Real incidents: PyTorch (heard as "SofiTorch"; UNCERTAIN) was hit through its self-hosted CI runners (a pull request could leave a process running that later stole publishing secrets) and through a public PyPI package that copied the name of a package from their own index; the real PyPI took priority. A PyPI admin token was also leaked by mistake on Docker Hub.
- [23:07] PyPI had just introduced attestations: GitHub signs that a file was built there.
- [24:41] His view: this is about authentication, not security; it pushes projects toward GitHub and big companies; SBOMs (software bills of materials) fit the same trend. He labels this his own "conspiracy theory".
- [26:57] Closing point: nobody reviews what code is on PyPI, and builds can use the network, so there is no way to reproduce a binary from its source. He calls it performative security and says distributions still have a role. A questioner says the gpg command line is painful to use.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep self-hosted runners off pull requests from forks; only same-repo branches may use the lab runner (we already do this in the image workflow) | Take | CI on GitHub Actions, R530 lab runner | The PyTorch case: an outside PR left code on a reused runner and stole secrets |
| Keep gateway Python installs hash-pinned, binary-only, no network index at install time (we already do this with pip --require-hashes and --no-index for our own wheels) | Take | Capability gateway (Python/FastAPI) image layer | Blocks the name-confusion attack and silent package swaps |
| Move gateway dependencies to Debian python3-* packages where trixie has them (our note) | Adapt | Gateway, Debian-native-first rule | The speaker's point: distro packages are reviewed, licensed and come from one trusted archive |
| Never mix a private package index with public PyPI by name; if we ever host one, use names that cannot clash (our note) | Take | Kits, SDK, CI | Dependency confusion is a named real attack in the talk |
| Keep publishing tokens short-lived and per-purpose; prefer OIDC-style trusted publishing from CI (our note) | Adapt | Release pipeline, signing | Long-lived global tokens were the weak point in the leaked-admin-token case |
| Keep reproducible builds as a hard goal for the image (our note) | Take | Image build (snapshot.debian.org, mmdebstrap-style) | The talk's strongest argument against PyPI is that its builds cannot be reproduced |
| Do not treat download counts or stars as a trust signal when picking Market apps (our note) | Take | Market curation | The speaker shows these numbers are trivially faked |

## Debian packages, tools and commands named
- PyPI — the public Python Package Index — not a Debian package; the talk's subject.
- pip — Python package installer — used in his download-faking experiment.
- curl — command-line HTTP client — used in a loop in the same experiment.
- PGP / GnuPG (gpg) — signing and encryption tool — PyPI dropped PGP signatures, per the talk.
- Firejail — a Linux sandbox that blocked USB keys by default — he uses it.
- Google Authenticator — phone app for one-time passwords (OTP) — mentioned as the usual 2FA app.
- Trusted publishers, attestations — PyPI features tied to GitHub CI — not Debian.
- Docker Hub — container image site where an admin token leaked — not Debian.
- Codeberg — code hosting site where his tool now lives.
- SBOM — software bill of materials, a list of what is inside a build.
- HTTP range header — asks a server for only part of a file — used to fake downloads cheaply.
- USB security keys — hardware tokens you press to log in — given out by PyPI to critical projects.
- Self-hosted runners — CI machines you run yourself — the weak point in the PyTorch case.
- The talk names no Debian packages directly beyond saying it uses "Debian packages" instead of PyPI.

## Open questions and things to verify
- Speaker's name: likely a mishearing; we did not confirm it (UNCERTAIN).
- "Since May 23" is probably May 2023 for PyPI dropping PGP signatures (UNCERTAIN as heard).
- The PyTorch incident details are told from memory in the talk; read the original write-ups before citing them.
- The one-to-four-months recovery time is his reading of public PyPI issues, not an official figure.
- Attestations were "this week" at talk time; their state has surely moved on since 2024.
- Several parts are jokes or personal opinions (the "conspiracy theory" about GitHub and SBOMs); treat them as opinion, not fact.
- (our note) Check how many of the gateway's pinned wheels already exist as trixie python3-* packages; that tells us how far Debian-native-first can go there.

## One line from the talk
"No one is checking what the code is."
