<!-- SPDX-License-Identifier: Apache-2.0 -->
# DNS Transport Security in Debian

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=D_qXbbve9Pk |
| Event and speaker | DebConf18 (per the archive link in the transcript header); speaker named as Eric Dorland, a Debian developer who packages dnscrypt-proxy |
| Length | 22 min |
| Area | net |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a clear map of encrypted DNS options; useful once, dated in its provider details |

## The answer first
The talk explains how to hide DNS lookups from the network, and which Debian tools can do it. For OneMind it gives one small, cheap win: turn on DNS over TLS in the resolver the box already uses. The provider details are from 2018 and are out of date.

## What the talk says
- [01:14] In some places (he names the United States) ISPs may legally collect and sell browsing history. Even with HTTPS, DNS lookups still leak which sites you visit, and encrypting them also hinders mass-surveillance tooling. It does not hide where your packets go; that would need something like Tor.
- [02:35] DNSSEC proves answers were not changed, but it does not hide them. Encryption is a separate job.
- [03:58] Three transports are described. DNSCrypt is early, custom, never standardised, and the speaker calls it likely dead. DNS over TLS (DoT) is standardised and uses port 853. DNS over HTTPS (DoH) rides on port 443 and was still a draft then.
- [08:11] Big public resolvers (Cloudflare, Google, Quad9) each had different logging promises. Quad9 blocks known-bad domains and strips the client-subnet hint.
- [13:33] Small providers have less crowd to hide in, so privacy is weaker. Encryption only covers the hop to the resolver; the resolver's own lookups to the authoritative servers were not encrypted. Spreading queries across several providers limits what any one sees.
- [15:36] In Debian: unbound can forward over DoT (not DoH). dnscrypt-proxy (version 2, rewritten in Go) handles all three protocols and can rotate between providers. systemd-resolved gained DoT in systemd 239, off by default.
- [17:57] Firefox 62 was to add DoH built in, with Cloudflare as the default.
- [19:22] Oblivious DNS was mentioned as a research idea where no single party sees both who asked and what was asked. The speaker did not think an implementation existed yet.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Ship DNS over TLS to a chosen resolver using the resolver we already run (our note: systemd-resolved or unbound in Debian 13 both support it) | Adapt | Box networking image config | Hides which sites and update servers a home box talks to; one config file |
| Make the upstream resolver a setting the owner picks, not a hard-wired big provider | Adapt | Box setup / settings screen | Fits "owner holds the keys"; avoids a single company seeing all lookups |
| Do not adopt DNSCrypt or run DoH proxies | Not for us | Networking | Speaker thinks DNSCrypt is probably dead; (our note) DoT is enough for a box |
| Watch Oblivious DoH style designs | Watch | Future privacy work | Speaker: no implementation yet in 2018; (our note) later standardised, check later |

## Debian packages, tools and commands named
- unbound (resolver; drop-in files in its conf.d folder, then reload)
- dnscrypt-proxy (2.0 rewrite in Go; speaks DNSCrypt, DoT, DoH)
- systemd-resolved (DoT from systemd 239)
- resolvconf (dnscrypt-proxy sets itself as local resolver when installed with it)
- Firefox 62 DoH setting

## One line from the talk
"It's not DNS. There's no way it's DNS. It was DNS."
