<!-- SPDX-License-Identifier: Apache-2.0 -->
# Enforcement of a system-wide crypto policy

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=Xd0wV09PCtc |
| Event and speaker | DebConf15 (from the archive link). Speaker not named; talks about Fedora's work and says they were the upstream author of GnuTLS |
| Length | 17 |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — the idea (one setting decides how strong all crypto on the box is) fits us, but the talk is a 2015 Fedora status report |

## The answer first
The talk argues that an operating system should set one crypto strength level for every program, instead of each app having its own cipher list.
Fedora did this with three levels (legacy, default, future) and a magic keyword that libraries replace with the system level.
For OneMind: decide one crypto level for the whole box image, set it once in OpenSSL and GnuTLS system config, and test it in QEMU.
Start conservative; turning old protocols off too fast breaks things within minutes.

## What the talk says
- [00:00] Goal: the distribution or the admin sets the crypto rules, not each program's source code. You then know what security level the whole system runs at.
- [00:38] Reason 1: less work for admins. Today you read long hardening guides (bettercrypto.org is named) and edit every server's cipher list (the list of allowed encryption methods) by hand.
- [01:41] Reason 2: fewer bugs. Libraries that accept weaker settings than others create holes; the Logjam attack on TLS (TLS is the protocol behind https) is the example.
- [02:11] Reason 3: easier audits. After a policy is deployed you know which algorithms programs will use.
- [02:34] History: piloted in Fedora 21 (described as "last year") for GnuTLS and OpenSSL, with three levels. Legacy allows everything, even MD5, to reach very old machines. Default drops broken algorithms, around 80-bit strength. Future is much stricter and could not reach about 80% of the internet.
- [03:53] Fedora 22 moved Apache httpd, lighttpd, libmicrohttpd and command-line tools onto the policy. Fedora 23 added BIND so DNSSEC (signed DNS) can refuse broken algorithms.
- [04:40] How it works: servers using OpenSSL or GnuTLS take a "cipher suite string". Fedora agreed on one special string; when a library sees it, it loads the system-wide policy instead.
- [05:50] They changed the example config files shipped with packages to use that string. Apps with defaults written into their code were patched to use the policy.
- [06:37] Aim: cover everything, from signatures, MACs (message checksums), ciphers and key exchange to curves, key sizes, protocol versions and compression. GnuTLS covered all of it; OpenSSL only MAC, cipher and key exchange, because its string format is limited.
- [07:38] Patches for NSS (the TLS library in Firefox) and OpenSSL were sent upstream and still waiting. The speaker notes the NSS patch, with Fedora defaults, would have blocked Logjam.
- [09:21] Lesson 1: start conservative. Fedora 21 still allowed SSL 3.0 and RC4 and went smoothly. Dropping SSL 3.0 in Fedora 22 got a bug report within about ten minutes, often because of old Windows servers.
- [10:29] Lesson 2: upstream projects answer proactive security patches slowly, unlike urgent CVE fixes (a CVE is a published security bug).
- [11:07] Lesson 3: it pays off. For Poodle, CBC and RC4 attacks, changing one policy would have been easier than fixing each app.
- [11:50] Plans: get patches upstream, add Java TLS, later OpenSSH, Kerberos and GnuPG. They keep a public tracker and a project site (heard as "ZDHub", probably GitHub, UNCERTAIN); the goal is a policy that is not Fedora-only.
- [13:08] Q&A: CA certificates (the trusted list of website signers) are already shared across libraries in Fedora; the policy is about algorithms only. Someone notes cipher strings cannot express "system default AND only forward secrecy". Another points out that apps with hard-coded values are only moved to the system value, so one app needing looser settings forces the whole system looser; they ask for pushing upstreams to make everything configurable, and the speaker says that is not this project's job.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Pick one written crypto level for the whole image (minimum TLS version, banned algorithms) and record it in docs/DECISIONS.md | Adapt | image build, security | The talk's core point: one known level, easy to audit. We have no such decision in the repo today (our note) |
| Set the level in Debian's own config: OpenSSL `/etc/ssl/openssl.cnf` (MinProtocol, CipherString/SECLEVEL) and GnuTLS system priority file (our note) | Adapt | rootfs config | Debian native first; both libraries read a system file, no patching needed (our note, verify per library version) |
| Check whether Debian 13 ships a `crypto-policies` package before building anything (our note) | Watch | packaging | Fedora's tool may now exist in Debian; if so, use it rather than our own scripts (our note, unverified) |
| Start conservative, tighten later with a test run | Take | update policy, T1-T5 QEMU tests | Talk shows breakage within minutes when SSL 3.0 was dropped; tighten via an A/B update we can roll back |
| Add a test that our own services (gateway, NATS, Headscale) refuse weak TLS | Adapt | CI gate | Turns the policy into something checked, matching the "easier audit" argument (our note) |
| Cover OpenSSH and Go programs separately | Adapt | sshd config, Go daemon | Talk notes OpenSSH was not covered; Go (k3s, NATS, our daemon) uses its own TLS stack, not OpenSSL (our note) |

## Debian packages, tools and commands named
- GnuTLS — TLS library; speaker is its upstream — Debian status not stated in the talk
- OpenSSL — TLS library — Debian status not stated
- NSS — Mozilla's TLS library used by Firefox — not stated
- Apache httpd, lighttpd, libmicrohttpd — web servers / web library moved onto the policy in Fedora — not stated
- BIND — DNS server (DNSSEC) — not stated
- OpenSSH, Kerberos, GnuPG, Java TLS — named as future policy targets — not stated
- ca-certificates — shared trusted CA list; an audience member mentions Debian's /etc/ssl/certs (UNCERTAIN wording) — said to exist in Debian
- Iceweasel / Firefox — browser; audience says it stopped using the shared CA list (UNCERTAIN)
- bettercrypto.org — hardening guide website, not a package

## Open questions and things to verify
- The talk is from 2015. OpenSSL later added its own system-wide config options and Fedora's crypto-policies matured; current state needs checking (our note).
- Does Debian 13 ship a `crypto-policies` package, and is it used by default? Not covered by the talk (our note).
- The "future" level strength is heard as "around 11 bits", clearly a speech-to-text error (probably 128 bits). UNCERTAIN.
- The speaker's name is not said in the recording.
- How Go-based software (k3s, NATS) would follow any system policy is not discussed (our note).
- The Q&A comment that Firefox/Iceweasel stopped using Debian's CA store is UNCERTAIN in the transcript.
- Which crypto level fits field use with old TAK devices or old PCs on the same network? A "legacy" profile may be needed per box (our note).
- Should the owner be able to switch levels from the box UI, through the capability gateway with approval? Not covered (our note).
- Do RAUC, TUF and restic use their own crypto settings outside any system policy? Needs an inventory (our note).
- How a policy change would be tested before shipping: the talk gives no test method (our note).

## One line from the talk
"It's better to be conservative in the beginning when you deploy."
