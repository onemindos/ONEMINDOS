<!-- SPDX-License-Identifier: Apache-2.0 -->
# Boundery: A Debian Derivative for Non-technical Users to Build a Home Cloud

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=ySeJfGF7-ww |
| Event and speaker | DebConf19 (from the archive link in the transcript header; the host calls it the last session of the first day); speaker introduced as Nolan Leake |
| Length | 36 min |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 4 — the closest thing to our own product in the DebConf archive: same goal, same design choices, and an honest list of where it was hard |

## The answer first

Boundery was a one-person project with almost our exact aim: a Debian-based home server for people who never want to learn Linux. It confirms our main choices (read-only system, A/B updates, apps in containers, user data kept apart, a private network instead of open ports, spare recovery media). The single most useful thing to take is its "uninstall and reinstall fixes it" rule: every Market app must keep its data in one separate place so the app can be wiped and reinstalled without losing anything. The talk also shows that home email is a deep hole (blocked ports, relays, spam) that we should not promise lightly.

## What the talk says

- [00:27] Boundery is a platform for hosting cloud services at home. Email is the first and only app so far, picked because it is one of the hardest. The speaker previously founded Cumulus Linux, a Debian derivative for data-centre network switches.
- [02:06] The goal: your services and data, on hardware you own, all open source, with no Linux or admin knowledge needed.
- [02:30] Why: free cloud services must earn back their cost from you and do not mind losing one unpaying user. Smart-home devices send a light-switch press to a far-away data centre and back, and stop working when the internet is down. Camera footage is too private to hand over.
- [06:08] A few experts opting out changes little; network effects matter. If email shrinks to a handful of big providers they could one day drop the open protocol (SMTP, the standard way mail servers talk). So the tool must work for ordinary people.
- [08:00] The design must never need maintenance. FreedomBox is named as a neighbour, but it still shows Linux to the user and invites learning; Boundery targets people who never want that.
- [09:00] Techniques borrowed from phones and embedded devices: the system is read-only; the first process (init) is one shell script instead of systemd; updates write a new image to slot A or slot B and reboot. A read-only system also protects SD cards from corruption.
- [09:38] Apps are split into several read-only containers. User data (the mail folders) is the only writable part and lives apart. If an app misbehaves, uninstall and reinstall it; any damaged leftover state is gone and the data stays.
- [10:34] Management is through an app on a laptop (Linux, Windows, Mac), with a simple app store and very little configuration. A phone app is planned.
- [11:23] Hardware must be cheap and replaceable: a Raspberry Pi, a retired PC, or an old laptop (low power, and its battery acts as a built-in UPS, an uninterruptible power supply).
- [12:35] Planned backup: continuous, encrypted, built as a Merkle tree (a tree of checksums where one top value identifies everything). The system image and the root key live on an SD card that can be cloned from the app: one copy in the box, one with a friend, one hidden. A new board plus one card restores the box.
- [13:51] Security: data on disk is encrypted; each service gets its own Let's Encrypt certificate (heard garbled); internal services listen only on an encrypted overlay network (a private network layered over the internet), currently ZeroTier; each container may talk only to the neighbours it needs. Stateless parts such as the spam filter are restarted after every message, so a break-in sees only the one message that caused it.
- [16:17] Demo: the desktop app asks for the Wi-Fi network and which SD card to use, then writes the image, the Wi-Fi password and a pairing key. After first boot (about 15 minutes for flash plus boot) the user creates an account and installs email from the store.
- [21:46] The hard problems of home email. Home internet providers block outgoing mail port 25, and receivers reject home addresses. Fix: a relay that forwards only at the TCP level, so the encrypted (TLS) session runs end to end and the relay cannot read mail. To stop spammers, the relay counts the bytes of the receiving server's replies to estimate the number of recipients and rate-limits on that (roughly 20 to 40 messages a day).
- [24:47] Incoming mail is hit by carrier-grade NAT (many homes sharing one public address) and blocked inbound ports. Fix: a reverse relay that picks the right home server from the mail record name and the greeting command.
- [26:03] Open worries: you cannot trust a binary image without reproducible builds; and closed firmware sits under everything (coreboot on some x86 laptops; Raspberry Pi boot firmware partly reverse-engineered).
- [28:13] Naming: each user gets a subdomain; the project's name server hands authority for that subdomain to a name server running on the home box.
- [31:43] Honest gaps: backups are not implemented at all; router port forwarding is manual, and UPnP (automatic port opening) refuses ports below 1024; no phone app yet. In questions: the speaker runs the relay himself for now.
- [34:10] Maturity: the code is public, but there was no ready image to download yet, and the speaker says the chat channel is almost certainly just him.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Require every Market app to keep user data in one declared volume, so "remove and reinstall" never loses data | Take | Market, k3s app packaging | This is how the talk makes apps self-healing for non-technical owners. It also makes restic backups simple: back up the declared volume. |
| Read-only root with A/B slots | Take — we already do this | Image, RAUC updates | Same choice, same reasons (corruption-proof, safe automatic update). We add health-checked rollback and signed metadata, which the talk does not mention. |
| Keep systemd; do not copy the single-shell-script init | Not for us | Image | We rely on systemd units, the TPM unlock path and greetd. (our note: a hand-made init would break the Debian-native-first rule.) |
| Services reachable only over the private mesh by default; nothing on the open internet unless the owner turns it on | Take — matches our direction | WireGuard mesh via Headscale, gateway | Same idea as the talk's overlay, but with our own self-hosted engine instead of a third-party service. |
| Per-app network rules: each app container talks only to named neighbours | Adapt | k3s (NetworkPolicy), Market app manifest | The talk's chain of isolated containers limits what one break-in can reach. (our note: k3s ships a network policy controller; make a default-deny policy part of the app template.) |
| Throw-away workers for risky parsers (start per job, destroy after) | Watch | Market apps that parse untrusted input, AI tools | Strong idea, but only worth it for a few apps. Note it in the app guidelines. |
| Cloneable recovery media in three places, set up from the app | Adapt | Recovery kit, setup flow | Close to our recovery kit and "three places" rule. The talk's version keeps the root key on plain removable media; ours must stay protected by the owner's keys and the TPM. |
| Do not promise self-hosted email in the first release; if ever, it needs a relay and a spam-limit design | Watch | Market roadmap | The talk spends several minutes on why home email is blocked in both directions and needs outside relays run by someone (the speaker himself, at the time). |
| One-step media writer that also carries Wi-Fi and a pairing key | Adapt | Signed installer, phone/desktop pairing | A good first-run pattern for boards without a screen (Raspberry Pi, Jetson). Secrets on the card need care. |

## Debian packages, tools and commands named

- Boundery — the project itself; a Debian derivative; code said to be on GitLab; not a Debian package.
- FreedomBox — a similar home-server project; described as a neighbour (it is a Debian project, but the talk does not say so).
- Cumulus Linux — Debian derivative for network switches, the speaker's earlier work.
- ZeroTier — encrypted overlay network used for internal services; Debian status not stated.
- Let's Encrypt — free certificate authority used per service (heard garbled).
- Postfix — mail transfer server used for incoming and outgoing SMTP; Debian status not stated.
- SpamAssassin — spam filter, isolated in its own container.
- Dovecot — IMAP server (lets devices read mail).
- Roundcube — webmail interface shown in the demo.
- LMTP, SMTP, IMAP, TLS, SNI — mail and encryption protocols named.
- Tor — suggested to hide who is talking to whom through the relay.
- coreboot — open firmware for some x86 machines.
- UPnP — automatic router port opening; cannot open ports below 1024.
- fsck — file system repair tool, used as an example of what users must never face.
- WordPress with ActivityPub, Mastodon, GitLab — named as future apps.

## Open questions and things to verify

- The talk is from 2019 and the project was one person's work; whether it is still alive is not known from the talk (our note: check before citing it as a living competitor).
- Which container engine and which Debian release the image is built on were not stated.
- Backups were described in detail early on, then admitted as not built. Treat the backup design as an idea only.
- The mutual "give storage, get storage" backup scheme was a sketch with unsolved problems.
- The relay rate limit numbers (20 to 40 a day) were given as an example, not a measured setting.
- The demo domain and the exact spelling of the project (the transcript hears "boundary"; the title says "Boundery") — UNCERTAIN in places.
- Raspberry Pi firmware status was described for 2019 hardware and has changed since (our note).

## One line from the talk

"One thousandth of a person can easily manage one server."
