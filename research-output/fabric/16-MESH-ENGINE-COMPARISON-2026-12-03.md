# Mesh engine comparison: Headscale + Tailscale vs NetBird vs Nebula vs plain WireGuard

Written 2026-12-03. Serves: D-025 (remote access = Headscale), the neutral mesh layer #876, NETWORKING.md N-R8 / §4–5.5, IMG-MESH-01, the "reach from anywhere" plan (LAN → own Headscale → domain → relay, no Tailscale Inc service), and the earlier deep dive `research/dive-mesh.md` (2026-12-02).

Method: GitHub API (stars, licence, dates, releases, contributors) pulled 2026-12-03; LICENSE files and source read directly from each repo's default branch; official docs pages fetched. Every fact has a URL. Anything I could not confirm from a primary source is marked **UNVERIFIED**.

**Terms.** *Control plane / coordinator*: the server that hands out addresses, keys and access rules. *Relay*: a server that forwards already-encrypted packets when two devices cannot reach each other directly (Tailscale calls it DERP; NetBird "relay"; Nebula "relay"). *STUN*: a small UDP service that tells a device its public address, used for hole punching. *Hole punching*: both sides send packets at once so their NATs open a path. *CGNAT*: carrier-grade NAT (the phone company's NAT in front of your NAT), which often makes hole punching fail, so a relay is needed. *Embedding*: linking the mesh client into our own Go program or phone app instead of installing a separate app.

---

## 0. The headline finding: our dnsfallback problem is already fixed upstream, we just have not taken the release

- Tailscale commit `c7b017dc17` (2026-11-22), "net/dnsfallback: only resolve Tailscale's own names, and not when offline": https://github.com/tailscale/tailscale/commit/c7b017dc17
- After it, `fallbackResolver.Lookup` returns `ErrNoFallback` for any name that is not `tailscale.com`, `*.tailscale.com` or `*.tailscale.io`, and refuses when no interface is up. Source: https://github.com/tailscale/tailscale/blob/main/net/dnsfallback/dnsfallback.go and https://github.com/tailscale/tailscale/blob/main/net/dnsfallback/fallbacknames/fallbacknames.go
- So a client pointed at `control.onemind.internal` no longer asks `derpN.tailscale.com` to resolve our control name when the control dial fails.
- The fix is in **v1.106.0 and later** (GitHub compare `c7b017dc17...v1.106.0` = "ahead", i.e. contained; v1.106.3 published 2026-12-02): https://github.com/tailscale/tailscale/compare/c7b017dc17...v1.106.3 , https://github.com/tailscale/tailscale/releases/tag/v1.106.3
- We pin **Tailscale 1.104.6** (`deploy/pins.env`, `os/rootfs/fetch-onemind.sh`), which does not have it.
- Upstream still plans to remove DERP-based fallback entirely (issue #21028, open since 2026-08-29): https://github.com/tailscale/tailscale/issues/21028
- Residual: the static DERP list (`dns-fallback-servers.json`) is still compiled in, and fallback can still fire for `*.tailscale.com` names (e.g. `log.tailscale.io` if logging were on, `pkgs.tailscale.com` for update checks). Our `--no-logs-no-support` + `TS_NO_LOGS_NO_SUPPORT=true` already stop log upload (source: https://github.com/tailscale/tailscale/blob/main/envknob/envknob.go , flag in https://github.com/tailscale/tailscale/blob/main/cmd/tailscaled/tailscaled.go ). A self-built `tailscaled` with build tags `ts_omit_logtail,ts_omit_clientupdate,ts_omit_netlog` removes that code entirely (tags listed in https://github.com/tailscale/tailscale/blob/main/feature/featuretags/featuretags.go ).
- Action items (see §6): bump Tailscale to ≥1.106.3 together with Headscale ≥0.29.8 (0.29.8 is needed for v1.106 clients, per `research/dive-mesh.md`), and keep the planned CI "no traffic to Tailscale Inc" egress test as the proof.
- A second, new outbound call to watch: Headscale `main` (unreleased 0.30.0) adds `auto_update.check_versions`, **default true**, which fetches `https://pkgs.tailscale.com/stable/?mode=json` at start and every six hours. Set it `false` when we move to 0.30. Source: https://github.com/juanfont/headscale/blob/main/docs/ref/config-example.yaml (not present in v0.29.8: https://github.com/juanfont/headscale/blob/v0.29.8/config-example.yaml ). Our firstboot config already has `derp.urls: []`, `disable_check_updates: true`, `logtail.enabled: false` (`os/rootfs/layers/onemind/usr/lib/onemind/onemind_firstboot.py`). Note Headscale's own example config ships `derp.urls: [https://controlplane.tailscale.com/derpmap/default]`, so anyone deploying from upstream defaults would use Tailscale Inc relays.

---

## 1. Headscale + Tailscale open-source client

### Licence
| Component | Licence | Source |
|---|---|---|
| Headscale (control + embedded DERP) | BSD-3-Clause | https://github.com/juanfont/headscale/blob/main/LICENSE |
| tailscale/tailscale (tailscaled, CLI, tsnet, derper, magicsock) | BSD-3-Clause | https://github.com/tailscale/tailscale/blob/main/LICENSE |
| tailscale-android (full Android app) | BSD-3-Clause | https://github.com/tailscale/tailscale-android |
| libtailscale (C library over tsnet) | BSD-3-Clause | https://github.com/tailscale/libtailscale |
| tailscale/wireguard-go fork | MIT | https://github.com/tailscale/wireguard-go |
| macOS / Windows GUI | closed source ("the daemon is open source and the GUI is closed source") | https://tailscale.com/opensource |
| iOS app | not in any public repo; not mentioned on the open-source page | **UNVERIFIED** that it is closed (no source found) |

No relicensing found for any of these. Contribution model (DCO vs CLA): **UNVERIFIED** (CONTRIBUTING.md has no CLA text).

### Phone apps
- Official Android app: Settings → Accounts → "Use an alternate server" → Headscale URL, or auth key. https://headscale.net/stable/usage/connect/android/
- Official iOS app: Log in… → "Use custom coordination server". https://headscale.net/stable/usage/connect/apple/
- Headscale aims to support "the last 10 releases of the Tailscale client" on all platforms. https://headscale.net/stable/about/clients/
- **Embedding in our own app:** Android, yes — the whole app is BSD (fork and rebrand, VpnService). iOS, no open app to fork; we would wrap the Go core (gomobile or libtailscale) in our own NetworkExtension packet tunnel. Feasible (that is how the closed app works, per its architecture) but the extension, memory limits and App Store review are our work. Effort and NE memory headroom: **UNVERIFIED**.

### NAT traversal
- Best of the four: STUN + simultaneous UDP hole punching, port-mapping (UPnP/NAT-PMP/PCP), DERP relay over HTTPS/443 as always-works fallback, and "peer relays" (a node relays for others). Description: https://tailscale.com/blog/how-nat-traversal-works ; Headscale lists embedded DERP and peer relays as supported: https://headscale.net/stable/about/features/
- Relay fully self-hostable: Headscale's embedded DERP (we run region 999) or standalone `derper` (BSD, same repo).

### Vendor contact (with Headscale + our config)
| Call | Off switch | Source |
|---|---|---|
| Log upload to log.tailscale.io | `--no-logs-no-support` / `TS_NO_LOGS_NO_SUPPORT` (we set both); or build tag `ts_omit_logtail` | envknob.go, tailscaled.go, featuretags.go (links above) |
| DNS fallback via derpN.tailscale.com | **Fixed for non-Tailscale names in ≥1.106.0**; fully removable only by patch | §0 |
| Default DERP map from controlplane.tailscale.com | Headscale `derp.urls: []` (we do) | config-example.yaml |
| Client auto-update / version check | build tag `ts_omit_clientupdate`; remote update needs opt-in env `TS_ALLOW_ADMIN_CONSOLE_REMOTE_UPDATE` | envknob.go |
| Headscale version check | `disable_check_updates: true` (we do) | config-example.yaml |
| Headscale 0.30 client version check (pkgs.tailscale.com) | `auto_update.check_versions: false` | config-example.yaml (main) |
| Official phone apps | app-internal behaviour not auditable on iOS | **UNVERIFIED** |

### Go embeddability
- `tailscale.com/tsnet`: a full node inside a Go process, userspace (no TUN, no root). https://pkg.go.dev/tailscale.com/tsnet . Our Go daemon / `onemind` CLI could join the mesh without tailscaled.
- A Rust port exists (`tailscale/tailscale-rs`, used by Headscale's integration tests: https://github.com/juanfont/headscale/blob/main/Dockerfile.tailscale-rs ). Maturity **UNVERIFIED**.

### Maturity (GitHub API, 2026-12-03)
- Headscale: 46,391 stars, created 2020-06, ~281 contributors, releases roughly monthly (v0.29.3 2026-07-29 … v0.29.8 2026-11-26). Community project; README: "one of the active maintainers … is employed by Tailscale" and may work on it during work hours. https://github.com/juanfont/headscale
- Tailscale: 40,193 stars, created 2020-01, releases every 1–3 weeks (v1.104.4 2026-10-28 … v1.106.3 2026-12-02); controlled by Tailscale Inc. https://github.com/tailscale/tailscale/releases

### Features
ACLs/grants + tests, tags, MagicDNS + split DNS + extra records, exit nodes, subnet routes, Tailscale SSH, OIDC (groups not usable in ACLs), Taildrop, ephemeral nodes, embedded DERP, peer relays. https://headscale.net/stable/about/features/ . **Scope limit:** Headscale "implements a narrow scope, a _single_ Tailscale network (tailnet)" (README). No multi-tenant; box-to-box = one tailnet per hub, or nodes in two tailnets is not possible in one tailscaled (**UNVERIFIED** — a tsnet instance per tailnet works in-process). Tailnet lock not listed.

### Long-term risk
- Low licence risk (BSD everywhere that matters; a hostile relicense could be forked from the last BSD commit).
- Protocol risk: Tailscale Inc changes the control protocol at will; Headscale must chase it (0.29.8 was needed for v1.106 clients). Headscale's bus factor is small (a few maintainers) but it is the most-starred project here.
- iOS depends on Tailscale Inc's closed app honouring custom servers.

### Effort for us
- Keep as-is: ~0.5 person-week now (bump pins, add `check_versions: false` on 0.30, egress test), ~1–2 person-weeks/year of pin chasing.
- Self-built hardened `tailscaled` with omit tags + 1-file fallback patch, reproducible build in our image pipeline: ~1–2 person-weeks, then rebase per release.
- Own branded Android app (fork tailscale-android): ~3–4 person-weeks. Own iOS NetworkExtension around the Go core: ~6–10 person-weeks (**UNVERIFIED** estimate; App Store entitlement risk).
- tsnet in the Go daemon: ~1–2 person-weeks.

---

## 2. NetBird (fully self-hosted)

### Licence (relicensed 2025-08-05)
| Component | Licence | Source |
|---|---|---|
| Client (`client/`), embed library, shared code | BSD-3-Clause | https://github.com/netbirdio/netbird/blob/main/LICENSE |
| `management/`, `signal/`, `relay/`, `combined/` | **AGPL-3.0** since commit 92ce5afe80, 2025-08-05 ("Dual license: apply AGPL-3.0 to management/, signal/, and relay directories") | https://github.com/netbirdio/netbird/commit/92ce5afe80 , https://github.com/netbirdio/netbird/blob/main/management/LICENSE |
| Dashboard | AGPL-3.0 | https://github.com/netbirdio/dashboard |
| Android app | **GPL-3.0** | https://github.com/netbirdio/android-client |
| iOS app | **GPL-3.0** | https://github.com/netbirdio/ios-client |
| CLA | Yes, to NetBird GmbH (Berlin) | https://github.com/netbirdio/netbird/blob/main/CONTRIBUTOR_LICENSE_AGREEMENT.md |

AGPL fit: acceptable under our rule **only** if we run management/signal/relay as separate, unmodified server binaries. Any patch to them (e.g. to remove a call-home) must be published to users who reach it over the network. The phone apps are GPL-3.0: forking them makes our phone app GPL-3.0 — not Apache-compatible for our own app code.

### Phone apps
- Official open-source Android and iOS apps exist and can point at a self-hosted management URL (**UNVERIFIED** exact menu path; the apps default to NetBird's cloud — `https://api.netbird.io:443` appears 37 times in the code).
- Embedding: client core is BSD Go with `client/android`, `client/ios`, `client/mobile` packages (https://github.com/netbirdio/netbird/tree/main/client) usable via gomobile; the app shells around them are GPL.

### NAT traversal
- ICE (pion-based) hole punching with STUN, fallback to NetBird's own relay server (WebSocket and QUIC listeners: https://github.com/netbirdio/netbird/blob/main/relay/server/server.go ) — TURN/coturn in older setups. All self-hostable; the quick-start runs "management, signal, relay, STUN" as one combined server plus dashboard, with an embedded Dex IdP. https://docs.netbird.io/selfhosted/selfhosted-quickstart
- Quality vs Tailscale under CGNAT: **UNVERIFIED** (no independent primary measurement found).

### Vendor contact
| Call | Off switch | Source |
|---|---|---|
| Management anonymous usage metrics to `https://metrics.netbird.io` | `--disable-anonymous-metrics` (default **on** = sends) | https://github.com/netbirdio/netbird/blob/main/management/server/metrics/selfhosted.go , https://github.com/netbirdio/netbird/blob/main/management/cmd/root.go |
| GeoLite DB download from pkgs.netbird.io | `--disable-geolite-update` (default true = off) | management/cmd/root.go |
| Client version check `https://pkgs.netbird.io/releases/latest/version` | started when the desktop GUI connects (`startUpdateManagerForGUI`); no separate flag found | https://github.com/netbirdio/netbird/blob/main/version/update.go , https://github.com/netbirdio/netbird/blob/main/client/server/server.go |
| Default management/signal/relay/STUN hosts (`api.netbird.io`, `signal.netbird.io`, `relay.netbird.io`, `stun.netbird.io`) | must override at enrol (`--management-url`) | grep of the client tree |

Removing the client version check requires a patch to BSD code (allowed); removing server metrics needs only the flag.

### Go embeddability
`github.com/netbirdio/netbird/client/embed` — "embed the NetBird client directly into Go programs" with `embed.New(Options{SetupKey, ManagementURL})`. BSD. https://github.com/netbirdio/netbird/blob/main/client/embed/doc.go

### Maturity
31,510 stars; created 2021-04; ~182 contributors; releases weekly to fortnightly (v0.83.1 2026-11-13 … v0.84.1 2026-12-01). Controlled by NetBird GmbH (commercial cloud). https://github.com/netbirdio/netbird/releases

### Features
Access-control policies, posture checks, DNS management, network routes and exit nodes, NetBird SSH, SSO/OIDC (embedded Dex or external IdP), REST API, web dashboard (**UNVERIFIED** feature-by-feature against docs; inferred from repo dirs `dns`, `route`, `client/ssh`, `idp`, `combined/` Dex handler). Multi-account on self-hosted: **UNVERIFIED**.

### Long-term risk
Already relicensed once (BSD → AGPL for servers, 2025-08); CLA lets NetBird GmbH relicense again (e.g. to source-available). Single-company control. Phone apps GPL.

### Effort
Migration from today: control-plane swap, gateway mesh layer rewrite (#876 is neutral, which helps), `onemind mesh` CLI, firstboot, image, phone pairing, CI: ~8–12 person-weeks. Ongoing: tracking a fast-moving release train plus a patch for call-homes.

---

## 3. Nebula (Slack / Defined Networking)

### Licence
| Component | Licence | Source |
|---|---|---|
| nebula (node, lighthouse, relay, nebula-cert) | MIT | https://github.com/slackhq/nebula/blob/master/LICENSE |
| Mobile Nebula (Android + iOS app) | **No LICENSE file in the repo** (GitHub API reports none; root listing has no licence file) — legally "all rights reserved" by default | https://github.com/DefinedNet/mobile_nebula |
| Defined Networking managed control plane (dnclient, admin) | proprietary SaaS | **UNVERIFIED** (not in public repos) |

### Phone apps
- Mobile Nebula on Play Store and App Store (links in its README) works with any self-run lighthouse; you load your own cert/config. https://github.com/DefinedNet/mobile_nebula
- Embedding: the app's Go core is built with gomobile (README). Because the repo has no licence, we **cannot legally fork it** without permission; we would write our own app around the MIT `nebula` library.

### NAT traversal
- Lighthouse-assisted UDP hole punching ("punchy") plus relays through other Nebula nodes (`am_relay`, `use_relays`), labelled **"EXPERIMENTAL: relay support"** in the reference config. https://github.com/slackhq/nebula/blob/master/examples/config.yml
- No HTTPS/TCP-443 relay: on networks that block UDP, Nebula has no fallback (**UNVERIFIED** that no TCP transport exists; none in `udp/`). Weakest under CGNAT and hostile Wi-Fi.
- Lighthouses and relays are fully self-hosted.

### Vendor contact
None found: the only URL literals in the Go tree are `http://nebula` local-API placeholders (grep of https://github.com/slackhq/nebula ). Best of the four.

### Go embeddability
`github.com/slackhq/nebula/service` — userspace (gVisor netstack) Nebula inside a Go program. https://github.com/slackhq/nebula/tree/master/service

### Maturity
18,594 stars; created 2019-11; ~90 contributors; releases every 1–3 months (v1.10.2 2026-01-21 … v1.12.0 2026-10-29). Controlled by Slack/Defined Networking maintainers. https://github.com/slackhq/nebula/releases

### Features
Certificate-based identity with groups, host firewall rules by group (ACLs at each node), lighthouse DNS (basic), `unsafe_routes` for subnet routes, built-in SSH *debug* console (not user SSH). No exit-node product, no SSO/OIDC, no enrolment/control API in open source — we would build key issuance, revocation (blocklist), rotation and the admin UI. Multi-network: one process per network.

### Long-term risk
Low licence risk for the core (MIT). High product risk: the phone app is not licensed for reuse, relays are experimental, and everything a "control plane" does is ours to build.

### Effort
~14–20 person-weeks: control plane (CA held by owner key, enrolment, revocation, config push), own iOS + Android apps, relay/443 fallback gap, CLI/gateway/CI rewrite.

---

## 4. Plain WireGuard + our own control plane

### Building blocks (all open)
| Block | Licence | Source |
|---|---|---|
| Linux kernel WireGuard | GPL-2.0 (kernel) | in Debian 13 kernel |
| wireguard-go (userspace, macOS/Windows/iOS/Android cores) | MIT | https://github.com/WireGuard/wireguard-go |
| wgctrl-go (configure WG from Go) | MIT (**UNVERIFIED** licence check) | https://github.com/WireGuard/wgctrl-go |
| WireGuard apps: wireguard-android (Apache-2.0), wireguard-apple (MIT) | **UNVERIFIED** licences | https://git.zx2c4.com/ |
| pion/ice + pion/stun + pion/turn (ICE hole punching, TURN relay) | MIT | https://github.com/pion/ice |
| Tailscale `derp` + `magicsock` packages (BSD, but tightly coupled to Tailscale's stack) | BSD-3-Clause | https://github.com/tailscale/tailscale |
| innernet (WG + own control server, Rust) — no NAT relay | MIT | https://github.com/tonarino/innernet |

### What we would build
1. Key distribution and enrolment (owner-held CA/keys, QR join, revocation, rotation).
2. Peer discovery / signalling service (NATS could carry it — see §8).
3. NAT traversal: STUN, ICE-style candidate exchange, simultaneous open, port-mapping (UPnP/PCP), path upgrade/downgrade, roaming.
4. Relay that works over TCP/443 when UDP is blocked, plus a TURN-like allocation protocol.
5. Name service (MagicDNS-equivalent), ACL compiler to per-node firewall rules.
6. Desktop clients for macOS/Windows/Linux (system extension on macOS, wintun on Windows).
7. iOS NetworkExtension and Android VpnService apps.
8. Interop test matrix across NAT types and carriers.

Estimate: **30–50 person-weeks** to reach today's Headscale + Tailscale parity, then a permanent maintenance load (NAT behaviour, OS VPN API churn). Phone, roaming and relay correctness are where most of it goes. Phones on plain WG configs have no NAT traversal, no relay and no key handout (`research/dive-mesh.md` §1.5).

### Vendor contact
None (we write it). **Licence:** clean (MIT/BSD/Apache blocks).

---

## 5. Optional, brief

| Project | Licence | Note | Source |
|---|---|---|---|
| innernet | MIT | WireGuard + CIDR-based control server; no relay, weak NAT story; 5,591 stars | https://github.com/tonarino/innernet |
| Netmaker | Apache-2.0 outside `pro/`; `pro/` under a separate PRO_LICENSE | open-core; 11,892 stars | https://github.com/gravitl/netmaker/blob/master/LICENSE.md |
| ZeroTier | MPL-2.0 for node/service; **controller under "ZeroTier Source-Available License"** (2025, commit 6623aa3a7d 2025-08-21, shipped in 1.16.0 2025-09-11); commercial use, including by non-profits, not permitted | Disqualified: self-hosted controller is not open source | https://github.com/zerotier/ZeroTierOne/blob/dev/LICENSE.txt , https://github.com/zerotier/ZeroTierOne/blob/dev/nonfree/LICENSE.md |

---

## 6. (a) Comparison table

| | Headscale + Tailscale OSS | NetBird self-hosted | Nebula | Plain WG, own control |
|---|---|---|---|---|
| Client licence | BSD-3 | BSD-3 | MIT | MIT/GPL-2 kernel |
| Server/control licence | BSD-3 (Headscale) | **AGPL-3.0** (since 2025-08-05) | MIT (lighthouse); no control plane | ours |
| Relay licence | BSD-3 (DERP) | AGPL-3.0 | MIT (relay = a node) | ours + pion MIT |
| Phone apps | Android BSD (forkable); iOS closed, supports custom server | Android + iOS **GPL-3.0**, custom server | Mobile Nebula **no licence** | write both |
| Embed in our app | tsnet (Go), libtailscale, tailscale-android | `client/embed` (BSD) | `service` package | wireguard-go |
| NAT / CGNAT | Best: STUN, port-map, DERP over 443, peer relays | Good: ICE + own relay (WS/QUIC) — UNVERIFIED vs TS | Weakest: UDP punch, experimental relay, no 443 | whatever we build |
| Relay self-hostable | Yes (running today) | Yes | Yes | Yes |
| Vendor call-home | Logs off by flag; DNS fallback fixed ≥1.106 for our names; static DERP list remains compiled in | Server metrics ON by default (flag off); client GUI version check, no flag | None found | None |
| Go library | tsnet | embed | service | wireguard-go, wgctrl |
| Stars / age / cadence | 46k + 40k / 2020 / monthly + 1–3 weeks | 31.5k / 2021 / weekly | 18.6k / 2019 / 1–3 months | n/a |
| Control | Community (Headscale) + Tailscale Inc (client) | NetBird GmbH, CLA | Slack / Defined Networking | us |
| ACL / DNS / exit / subnet / SSH / OIDC | yes / yes / yes / yes / yes / yes (no groups in ACL) | yes / yes / yes / yes / yes / yes (Dex) | yes (certs) / basic / no / yes / no / no | build all |
| Multi-box | single tailnet per Headscale | UNVERIFIED | one network per process | build |
| Relicense risk | low | **high** (done once, CLA) | low core; app unlicensed | none |
| Effort (us) | keep 0.5 pw now, 1–2 pw/yr; hardened client 1–2 pw | 8–12 pw migrate | 14–20 pw | 30–50 pw + upkeep |

## 7. (b) Recommendation for the long-term engine

**Keep Headscale + the Tailscale open-source client as the long-term engine, and harden it, rather than switch.**

Reasoning:
1. **NAT reach is the hardest problem, and Tailscale's stack is the strongest at it** (DERP over 443, port mapping, peer relays) — and it already runs on our box with our own relay.
2. **Licences are the cleanest:** BSD on control, client, relay and Android app. NetBird's servers went AGPL in 2025 under a CLA and its phone apps are GPL; Nebula's phone app has no licence; ZeroTier's controller is source-available.
3. **The concrete sovereignty bug (dnsfallback) is fixed upstream in v1.106.0** for our names; the rest of the call-homes are flags or build tags.
4. **Lowest effort**, and the gateway's neutral mesh layer (#876) keeps a switch possible later.

Plan, in order: (i) bump Headscale ≥0.29.8 + Tailscale ≥1.106.3; (ii) CI egress test that fails on any DNS/TCP to `*.tailscale.com`/`*.tailscale.io`; (iii) build our own `tailscaled` from source with `ts_omit_logtail,ts_omit_clientupdate,ts_omit_netlog` and the static fallback list emptied (small patch), reproducible in the image; (iv) tsnet inside the Go daemon for box-to-box and agent links; (v) later, a branded Android client from tailscale-android; iOS stays on the official app with a custom server until a NetworkExtension build is worth it.

**Main risk:** Tailscale Inc controls the client and protocol. A protocol change can break Headscale until it catches up (as v1.106 did), and our iOS story depends on its closed app. Mitigations: pin, test client upgrades in CI before phones get them, keep #876 neutral, and keep NetBird's BSD client + AGPL server (run unmodified) as the documented fallback engine.

## 8. (c) Is "plain WireGuard, build our own" worth it?

**No, not as the engine.** It would cost 30–50 person-weeks to reach today's parity, the work is concentrated where bugs are least visible (NAT, roaming, phone VPN APIs), and the only gain over the hardened Headscale path is removing a dependency on Tailscale Inc's protocol. What to build would be the list in §4 (enrolment, signalling, ICE, 443 relay, DNS, ACLs, three desktop clients, two phone apps, NAT test matrix). Keep plain kernel WireGuard (systemd-networkd) only for fixed links: the relay-VM uplink and site-to-site between boxes that never move, as `dive-mesh.md` already recommends.

## 9. (d) How the mesh and NATS fit together

- **Layering:** the mesh gives every device a stable private IP and name, encrypted, through NAT. NATS runs on top as the application message bus: subjects, request/reply, JetStream streams and KV. The mesh answers "can I reach that machine"; NATS answers "who gets this message, is it stored, who may publish it".
- **Box-to-box:** each box runs its own NATS server with its own accounts. Two boxes link with a **leaf-node** connection dialled over the mesh IP; account imports/exports decide which subjects cross. JetStream mirrors/sources replicate streams across boxes. One mesh per owner, many NATS accounts on top, means multi-box works even with Headscale's single-tailnet limit (owner's boxes share one tailnet; a *different* owner's box joins only by a leaf node over a narrow, separately approved path).
- **Phones and desktops:** connect to the box's NATS (WebSocket or TCP) at its mesh address; NATS user JWTs/NKeys signed by the owner's operator key give per-device permissions, separate from mesh ACLs. Defence in depth: mesh ACL decides who can open the port, NATS decides what they can do.
- **Does one reduce the need for the other?**
  - NATS does **not** replace the mesh: NATS has no NAT traversal or hole punching; a leaf node still needs an IP path (port-forward, public relay, or the mesh). NATS over the public internet with TLS is possible but puts a listening port on the internet, which our rules avoid.
  - The mesh does **not** replace NATS: none of the engines give pub/sub, persistence or per-subject auth.
  - Overlap worth using: NATS could be the *signalling* channel in a build-our-own WireGuard design (§4 item 2) — one reason that option is less work than it looks — but it does not change the recommendation.
  - Practical rule: bind NATS client and leaf ports to the mesh interface and loopback only; mesh ACLs allow `tcp/4222` (and leaf `7422`) only between the owner's devices and boxes.

## 10. Top uncertainties
1. Whether any other code path in tailscaled ≥1.106 still contacts `*.tailscale.com` in our configuration (the static DERP list is still compiled in). Needs the CI egress test, not reading.
2. iOS: whether we can ship our own NetworkExtension around the Tailscale Go core within iOS memory limits and App Store rules, or must rely on Tailscale Inc's closed iOS app indefinitely.
3. NetBird's real CGNAT performance vs Tailscale, and its self-hosted multi-account support — both unverified; they matter only if we ever exercise the fallback engine.
