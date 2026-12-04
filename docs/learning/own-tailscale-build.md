<!-- SPDX-License-Identifier: Apache-2.0 -->
# Our own Tailscale client build (D-044 point 1, issue #1648 step 5)

**What changed.** The OneMind image used to download Tailscale's ready-made `tailscale` and `tailscaled` from pkgs.tailscale.com. Now the image builds both from the open-source code (github.com/tailscale/tailscale, BSD-3-Clause) at the version we pin, with the parts that talk to Tailscale the company removed. Script: `os/rootfs/build-tailscale.sh`. Pins: `os/versions.lock.yaml`, `onemind_layer.tailscale_source`.

**Why.** D-044: no Tailscale company servers anywhere in the product. A setting that turns a feature off can be forgotten or flipped back; code that is not in the binary cannot run at all.

## Terms
- **Build tag:** a word passed to the Go compiler (`-tags ts_omit_logtail`) that leaves whole files out of the program. Tailscale ships a list of them (`feature/featuretags/featuretags.go` upstream) so that smaller builds can drop features.
- **Patch:** a small text file of line changes applied to the upstream code before building. Ours is `os/rootfs/tailscale/onemind-hardening.patch`; each change has a `OneMind (D-044)` comment.
- **Reproducible build:** the same source, compiler and flags give exactly the same bytes on any machine. We pin the digests (sha256 fingerprints) of the result, and the build fails if a rebuild gives different bytes.

## What is removed, and how

| Upstream behaviour | Company server | Removed by |
|---|---|---|
| Upload of logs | log.tailscale.com / *.log.tailscale.io | tag `ts_omit_logtail`, `ts_omit_netlog` |
| Checks for and installs client updates | pkgs.tailscale.com | tag `ts_omit_clientupdate` |
| Downloads appliance images from the CLI | pkgs.tailscale.com | tag `ts_omit_flashappliance` |
| Captive-portal probe (is there a hotel login page?) | controlplane/login.tailscale.com `/generate_204` | tag `ts_omit_captiveportal` |
| Asks the system proxy settings using a company URL | controlplane.tailscale.com | tag `ts_omit_useproxy` |
| Turns OAuth secrets into auth keys | api.tailscale.com | tag `ts_omit_oauthkey`, `ts_omit_identityfederation` |
| Default control server when none is given | controlplane.tailscale.com | patch: default is `https://controlplane.invalid` (`.invalid` never resolves, RFC 6761), so a node without `--login-server` fails closed |
| DNS fallback: when system DNS fails, ask Tailscale's DERP servers at built-in addresses | derpN.tailscale.com | patch: never asks, and no server list is built in |

The `tailscale debug derp-map`, `status`, `ping`, `nc`, `up` and `ip` commands the mesh suite uses are all still there.

## How we know it worked
`os/rootfs/check-tailscale-hosts.sh` searches each built binary for strings that only exist when the code that dials a company server is compiled in (for example the built-in DERP names `derp10.tailscale.com`, the request path `/bootstrap-dns?q=`, the log collection names `*.log.tailscale.io`, `https://pkgs.tailscale.com`). It does **not** search for plain `tailscale.com`: that appears hundreds of times in every build as harmless text (Go package names such as `tailscale.com/ipn`, capability names, help links, and a few names the client only compares against). The CI job `tailscale-build.yml` also runs the check on Tailscale's own release binaries and requires it to fail there, so a check that stopped matching would turn CI red. Finally the mesh suite (M-5 counters, M-9) watches real traffic from the image.

## Upkeep, about once per upstream release
1. Bump `TAILSCALE_VERSION` (deploy/pins.env, fetch-onemind.sh) and in `build-tailscale.sh` the tag, the commit (`git ls-remote https://github.com/tailscale/tailscale refs/tags/vX.Y.Z^{}`) and, if upstream's `go.mod` asks for it, `GO_TAILSCALE_VERSION` (fetch-onemind.sh `go-tailscale` digests from go.dev/dl).
2. Check the patch still applies; read upstream's changes to `net/dnsfallback`, `logtail`, `clientupdate` and `featuretags` for new company endpoints.
3. Run `TS_VERIFY=0 sh os/rootfs/build-tailscale.sh amd64 out/ts` (and arm64) on a build machine, copy the printed digests into the script and `os/versions.lock.yaml`, and let CI rebuild and compare.

## Not in this step
- `tsnet` (the client as a Go library) inside the desktop app, and the phone VPN services: later D-044 steps.
- The outbound-traffic CI check on hub and node (#1648 step 6).
