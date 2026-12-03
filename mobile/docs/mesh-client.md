<!-- SPDX-License-Identifier: Apache-2.0 -->
# The OneMind app as the box's mesh client (G10)

**What this is.** When the owner turns on *Settings → Reach from anywhere*, the phone joins the box's own
**Headscale** mesh (the box's control server), so the whole phone reaches the box and its apps by their mesh
names (`hub.onemind.internal`, `<app>.apps.onemind.internal`) from anywhere. There is no Tailscale account
and no Tailscale-hosted service: the app refuses any control address on `tailscale.com`, `tailscale.io` or
`ts.net` (src/mesh/mesh.ts).

## What is built (this change) and what is not

| Piece | State |
|---|---|
| Box: `POST /v1/mesh/device-keys` (core/onemind_core/routers/net.py) | Built. Signed-in owner session only (never an API token or agent), body-bound passkey step-up (operation `mesh.device_keys.create`, row `admin.high_risk`, L2 by default), single-use 10-minute untagged key in the owner's Headscale user, audited (`mesh.key.minted`, never the key), the owners' group pushed into the mesh policy. |
| Request contract | `owner_approval: true` and `biometric_step_up: true` are required fields. They state intent; the proof is the step-up grant (`OneMind-Step-Up`), which the phone makes with its biometric-unlocked passkey when the hub answers 401 `step_up_required`. |
| Join payload | `v, provider, control_url, ca_sha256, auth_key, key_id, expires_at, single_use, user, hub_name, names, routes`. The phone accepts it only if `ca_sha256` equals the CA it pinned from the `onemind-join:v2` QR (`ca=`), the key is single-use and expires within 15 minutes, and `routes` are only the mesh ranges (split tunnel). |
| Phone: parser, state, Settings line | Built: src/mesh/mesh.ts, MeshSection.tsx. The key is handed once to the native client and never stored; the secure store keeps only the mesh state. "Reach from anywhere: connected via your box" shows when the native client reports `connected`. |
| Native VPN module `OneMindMeshVpn` | **Not built yet.** src/mesh/vpn.ts is its JS contract (`start`, `stop`, `status`), looked up only when the build sets `EXPO_PUBLIC_ONEMIND_MESH_VPN=1`. Without it, Settings says the build has no mesh client and no key is requested. |

## Upstream libraries and licences (read from each project's LICENSE file on GitHub for this change)

| Library | Use | Licence |
|---|---|---|
| `tailscale.com` Go module (github.com/tailscale/tailscale): `ipn/ipnlocal`, `wgengine`, `net/tstun` | The client core: talks to Headscale, WireGuard data plane, NAT traversal, DERP | BSD-3-Clause |
| github.com/tailscale/tailscale-android | Reference for the Android binding: its Makefile binds a Go package (`libtailscale`) with `gomobile bind` into `libtailscale.aar`. Copy the pattern, build our own AAR | BSD-3-Clause |
| golang.org/x/mobile (`gomobile`) | Builds the Go core into an Android AAR or an Apple framework | BSD-3-Clause |
| github.com/tailscale/wireguard-go (pulled in by the core) | WireGuard in user space | MIT (WireGuard/wireguard-go's LICENSE; the fork's own file not re-read) |
| github.com/juanfont/headscale v0.29.7 (on the box, core/onemind_core/mesh.py) | The control server | BSD-3-Clause |
| github.com/tailscale/libtailscale | Not used: it embeds Tailscale into one process (tsnet), not a device-wide VPN | BSD-3-Clause |
| Wintun (Windows, desktop app) | TUN driver the Windows client needs | Source GPLv2; prebuilt signed DLL under its own binary licence. **Not on the D-035 list: founder decision needed before the Windows client.** |

Tailscale's own GUI apps for Windows, macOS and iOS are not open source (Headscale README); we use the
open-source core only. Pick the `tailscale.com` tag that Headscale v0.29.7 supports (UNVERIFIED here).

## Native module plan (follow-up, one PR per platform)

- **Android** (`modules/onemind-mesh-vpn`, Kotlin): a `VpnService` whose `Builder.addRoute` takes only the
  payload's `routes` (100.64.0.0/10, fd7a:115c:a1e0::/48), so only box traffic uses the mesh; the Go core from
  `gomobile bind` runs inside it with the control URL and pre-auth key, and trusts only the box CA whose sha256
  is `caSha256`. The OS asks the person for VPN consent once. No Google Play Services.
- **iOS and macOS**: a Network Extension packet tunnel (`NEPacketTunnelProvider`) around the same Go core built as
  an Apple framework. Needs the Network Extension entitlement on an Apple developer account.
- **Windows**: the Tauri desktop app with the Wintun driver (licence question above).

## Honest limits

One VPN at a time per device: with another VPN on, `status()` reports `other_vpn` and the app falls back to
the LAN, domain or relay paths. An always-on tunnel uses some battery; the split tunnel keeps it low. With the
mesh off on the box, the route answers 409 `mesh_off` and the phone keeps its other paths.

## Sovereignty check (BUILDER-BRIEFING item 10)

Works offline at home (the box is the coordinator); BSD/MIT code only in the app (Wintun pending); no outside
account or cloud; mesh state is the owner's (Headscale on the box); nothing calls home (the app refuses hosted
control planes); the owner's own keys (box CA) and update source; swappable behind `MeshService` and the
`OneMindMeshVpn` contract. Whether Debian 13 packages Headscale was not checked here (UNVERIFIED); the box
installs it with deploy/install.sh today.
