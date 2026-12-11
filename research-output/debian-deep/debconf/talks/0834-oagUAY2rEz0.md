<!-- SPDX-License-Identifier: Apache-2.0 -->
# Running your FreedomBox over Tor

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=oagUAY2rEz0 |
| Event and speaker | DebConf19 (2019); speaker Nathan Willis ("Nate"), a PhD student who describes himself as not an engineer or sysadmin |
| Length | 40 min |
| Area | net |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — a real user report on reaching a home box only over Tor; shows what breaks and what a box should ship |

## The answer first
The speaker kept a FreedomBox (a Debian-based home server with a web admin page called Plinth) reachable only through Tor "onion" addresses. It worked, but daily use was irritating. For OneMind the lessons are about remote access for a box behind a bad home router: one onion address per service, no real certificates, many apps not proxy-friendly. It is a field report, not a recipe.

## What the talk says
- [02:34] Why: the box was left in another country, and the router setup at a relative's house failed. SSH over Tor was the fallback, then it just kept working, so he kept it. The box ran Ubuntu LTS, not Debian; he chose FreedomBox because he could use any package from that distribution.
- [08:53] FreedomBox's Tor module has one checkbox that creates a hidden service. A hidden service maps a local port to a long .onion name, which is really a public key. No DNS or certificate authority is involved, and the traffic is encrypted end to end.
- [11:02] In theory every app under the main web server is reachable through that one hidden service, but the speaker says this is not entirely true. Apps on other ports or protocols (calendar server, chat) need their own hidden service.
- [12:08] FreedomBox runs several Tor instances, each as its own systemd service. The speaker made new ones with the tor-instance-create command, edited a small torrc file, and started the service, which wrote the key and address. The Tor website's multi-service advice did not match this setup.
- [13:28] Costs: many onion addresses to copy around, apps that break when not at the web root, no TLS in many apps, no user accounts in some, and some networks (such as universities) block Tor. Debugging is hard when Tor is the only way in.
- [14:20] Security advice: do not rely on the built-in onion encryption alone. Set up TLS for every service, or a reverse proxy when an app cannot do it, and note that some apps have no user accounts at all.
- [17:15] Tor Browser pain: certificate warnings every time (CAs cannot sign onion names), logins and sessions lost on every circuit break, no saved passwords, no sync, add-ons discouraged.
- [22:34] Non-browser apps need the "torify" wrapper (a Tor SOCKS proxy); calendar and chat apps often fail with it. Tor carries no UDP. Android is easier with Orbot and a CalDAV app.
- [33:34] Verdict after seven months: add a web UI for the calendar and contacts server (Radicale), allow any module to be exposed over Tor from Plinth, and prefer working mobile apps. Latency was fine in a question at the end.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Offer a Tor onion address as an optional way to reach a box with no port forwarding, off by default | Watch | Remote access, Headscale/WireGuard mesh | Our mesh is the main route; onion access could be a fallback for hostile or locked-down home routers (our note) |
| Use per-service tor instances via Debian's tor package and systemd | Adapt | Remote access, Market apps | If we ever do this, use Debian's native tor-instance-create rather than own scripts (our note) |
| Do not make Tor the only way in; keep a physical or local recovery path | Take | Recovery kit | The speaker needed someone to reboot the box when Tor failed |

## Debian packages, tools and commands named
- tor, tor-instance-create, torrc, torsocks / torify
- Tor Browser, Orbot (Android)
- FreedomBox, Plinth (its web admin, Django)
- Apache, systemd, OpenVPN, OpenWrt
- Radicale, InfCloud, Tiny Tiny RSS (TTRSS), Etherpad, Ethercalc, TVHeadend, ZNC, Quassel, DAVx5 (said "DavDroid"), Thunderbird with TorBirdy

## One line from the talk
"This is definitely a here's what I've tried talk."
