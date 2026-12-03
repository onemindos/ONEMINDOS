<!-- SPDX-License-Identifier: Apache-2.0 -->
# tests/e2e: the golden path, end to end

**Serves:** contract [`sdk/contracts/poc-v0.md`](../../sdk/contracts/poc-v0.md) §3 (gateway, actions,
audit), §5 (dashboard), §6 (deploy), §7 and §11.3 (agent principals, `/mcp`), §10.3 ("nothing
unscanned runs"), and the §12 routes as they ship. Epic **E2E-GOLDEN** in
[`docs/leap/STATUS.md`](../../docs/leap/STATUS.md).

> **In plain words.** Unit tests prove each part works on its own. This test proves the parts work
> **together**, the way a person would use them: install OneMind on a fresh Debian machine with the
> real installer, open the dashboard in a real browser, sign in, see the machine, install an app,
> approve it, watch it run, remove it. Then an AI agent asks for the same app over MCP (the protocol
> AI assistants use to call tools), cannot approve it itself, and the owner approves it. Finally the
> audit log, a hash chain where every line includes the fingerprint of the line before, is
> re-checked so nobody can have quietly edited history.

## What runs

| Step | How | Proves |
|---|---|---|
| 1. A real hub | [`harness/run.sh`](harness/run.sh): fresh Debian 13 VM, `deploy/install.sh --role hub` | the installer works from scratch (k3s, NATS, onemindd, gateway, dashboard) |
| 2. Contract check | `deploy/verify/verify.sh` on the unclaimed hub | the scripted §3/§11 checks (45 items), using the install token, and the full audit file |
| 3. Owner flow | [`specs/01-owner-golden-path.spec.ts`](specs/01-owner-golden-path.spec.ts), Chromium | sign in (and a wrong token refused), hub node **Online**, Market trust facts, an unscanned app's Install disabled with the reason, Install → Approvals → Approve → **succeeded** → Installed, Remove → Approve → **succeeded** |
| 4. Agent flow | [`specs/02-agent-mcp.spec.ts`](specs/02-agent-mcp.spec.ts), official MCP TypeScript client (`@modelcontextprotocol/sdk`, MIT) over Streamable HTTP | the agent lists tools (no approve/deny tool), reads nodes and apps, `request_action` → `awaiting_approval`; its own approve is `403`; a person token on `/mcp` is `403`; the owner sees "AI agent e2e-agent" on the card and approves; the agent's removal is approved the same way |
| 5. Audit | [`specs/03-audit.spec.ts`](specs/03-audit.spec.ts) + [`lib/audit.ts`](lib/audit.ts) | the hub's whole `audit.jsonl` re-hashes (a second, TypeScript implementation of `core/onemind_core/audit.py`); every action of this run names the right requester, an owner approver and `action.succeeded`; the agent's refused approve is audited |
| 6. Not merged yet | [`specs/04-landing-streams.spec.ts`](specs/04-landing-streams.spec.ts) | skipped with the reason; see below |

Unit tests for the audit verifier (no hub, no browser) are the `unit` project:
`npm run test:unit`. [`unit/fixtures/audit-sample.jsonl`](unit/fixtures/audit-sample.jsonl) was
written by core's own `AuditLog`, so the TypeScript check is pinned to the Python one.

### Steps that wait for other streams (skipped with a reason, switch on by themselves)
Contract §12 says a route exists only once its module ships. Each step below looks for its route in
`/openapi.json` (or its name in `GET /v1/instance` `features`) and runs as soon as it is there; the
owning stream then deepens the step.

| Step | Waits for | Detects |
|---|---|---|
| Open the installed app through the box app proxy | CORE-NET-P1 (networking stream: mesh proxy) | `features` has `app-proxy` |
| `GET /v1/me` names owner and agent | DEV-API-5, CORE-SEC-2 (identity) | `/v1/me` |
| First-owner setup, recovery-kit confirmation and passkey registration options | CORE-SEC-2 (passkeys, F-2), CORE-SEC-10 (household accounts), D-034 | `/v1/auth/setup`, `/v1/auth/passkeys/register/options` |
| Box CA published for pairing | CORE-SEC-1 (HTTPS, F-1) | `/v1/tls` |
| Events stream (SSE) | DEV-API-8 | `/v1/events` |
| Alerts | CORE-NOTIFY-1 | `/v1/alerts` |
| Backup status | CORE-BACKUP-2, CORE-BACKUP-8 | `/v1/backups/status` |
| `GET /v1/audit/verify` agrees | CORE-SEC-6, DEV-API-9 | `/v1/audit/verify` |

### D8 feature map checks

The normal installer harness opts its disposable guest into these tests. The tests create and
revoke short-lived test links and credentials in that guest. Browser videos, screenshots and
traces are off for tests that show those values.

| Feature | Evidence | Fixture |
|---|---|---|
| Dashboard onboarding | Walk through the browser wizard, verify the saved settings and reload into the dashboard | Fresh disposable installer VM |
| Files upload and sharing | Upload bytes, prove the link is closed until approval, download the same bytes anonymously and revoke the link | Real Files directory in the gateway's writable state directory |
| Agent token and kill switch | Mint a reader credential, use it and see revoke take effect. Stop a live agent, keep owner access and resume the agent | Disposable owner and agent on the installer VM |
| Add a machine | Issue a live one-time worker ticket, verify it names this box and revoke it | Actual enrollment also needs a second disposable machine and working mesh connectivity |
| Backup run | Approve the run and find a successful snapshot ID in its recorded units | Set `E2E_BACKUP_DESTINATION_ID` only for a verified disposable primary Restic destination with a confirmed backup recovery kit. The standard installer VM has no such destination, so on the harness run this is the one named, expected skip (`lib/expected-skips.json`); every other skip fails the run |
| First boot and physical box code | Appliance first-boot evidence comes from [the image battery](../../test/qemu/CRITERIA-FIRSTBOOT.md). Verifying a code from the physical screen also needs the appliance fixture | The installer VM cannot supply physical box evidence |

## Run it

```sh
# Locally (macOS or Linux with Lima 2.x): about 2.5 minutes on an Apple-silicon Mac
tests/e2e/harness/run.sh --backend lima            # --keep leaves the VM up, --reuse re-runs on it

# Linux with KVM (what CI does on ubuntu-24.04)
sudo apt-get install qemu-system-x86 qemu-utils cloud-image-utils
tests/e2e/harness/run.sh --backend qemu

# Against a hub you already have (no VM): the suite only
cd tests/e2e && npm ci --ignore-scripts && npx playwright install chromium
E2E_HUB_URL=http://127.0.0.1:8080 E2E_OWNER_TOKEN_FILE=owner.token E2E_AGENT_TOKEN_FILE=agent.token npm test
```

Without `E2E_HUB_URL` every golden step is skipped (with that reason) instead of failing.

**What the harness does, in order.** Start the VM (Lima: `template:debian-13`, no host mounts, only
the gateway port forwarded to `127.0.0.1:18080`; QEMU: the Debian 13 `genericcloud` image pinned by
sha512 in [`os/versions.lock.yaml`](../../os/versions.lock.yaml) `e2e_vm`, a cloud-init seed with a
fresh ssh key, user-mode network with `127.0.0.1` port forwards, KVM when `/dev/kvm` is usable). Copy
the working tree in. Run `install.sh --role hub`. Keep the owner token it prints once. Add an agent
principal `e2e-agent` the way an owner adds one by hand (a `sha256:` line in `/etc/onemind/tokens.yaml`).
Give the test app a scan record (below). Run `verify.sh` on the unclaimed hub, then Playwright from the host.
First-owner setup changes the gateway's approval requirements, so run the full golden path on a fresh hub.
Save the evidence and delete the VM. To recover from a CDN error, `E2E_INSTALL_CACHE` can point to
a directory of public pinned release files with their original names. The installer still verifies
its expected SHA-256 before accepting each cached file.

**The scan record is a stand-in.** The hub refuses to install an app without a passing scan from
the last 7 days (§10.3, F-7). The §9.4 app-gate that writes `scan.json` (PR #25) does not run on the
hub yet, so the harness writes one for `ntfy` only, marked `"e2e_fixture"`. Every other app stays
unscanned, and step 2 checks that the dashboard blocks it. When the app-gate lands, the harness should
run it instead (follow-up).

**Secrets.** The owner token and the generated agent token live in `out/secrets/` (0700, never
uploaded) and in `/root/e2e/` inside the VM. On GitHub both are masked. `install.log` is saved with
the owner and join tokens redacted. The suite reads tokens only from files. The masking commands
go to the runner's stdout only, never into `harness.log`. The sign-in helper sets the token field
through an evaluate step, because Playwright writes `fill`/`type` values into the HTML report's
step titles. Traces record every Authorization header, so CI does not keep them unless
`E2E_TRACE=1` is set.

**Artifacts** (`out/`, uploaded by CI without `secrets/` and `vm/`): `summary.txt`, `harness.log`,
`install.log`, `verify.txt`, `playwright-report/` (HTML), `test-results/` (a screenshot and a video
per browser test; a trace on failure, locally only), `junit.xml`, `audit.jsonl`, `journal.txt` (gateway, onemindd,
NATS), `k8s.txt`.

## First boot on an appliance

The `appliance` project claims a fresh disposable appliance with the six-digit code displayed on
its screen. Set `E2E_APPLIANCE_DISPOSABLE=1`, `E2E_APPLIANCE_URL` to the trusted HTTPS test URL and
`E2E_APPLIANCE_CODE_FETCH` to a local executable. After the browser requests setup, the executable
must read the appliance's screen and write only the six digits to stdout. Run `npx playwright test
--project=appliance` from `tests/e2e`. Screenshots, videos and traces are disabled for this project.
The installer VM's golden project tests dashboard onboarding with its install credential.

## Spatial: WebXR without a headset (issue #813)

> **In plain words.** A WebXR page needs a headset to enter VR or AR. IWER (Meta's Immersive Web
> Emulation Runtime, MIT, npm `iwer` pinned in `package.json`) is a pretend headset inside a normal
> browser: it replaces the browser's WebXR API before the page loads, reports itself as a Quest Pro
> or a Quest 3, and lets a test move the controllers, pull a trigger, switch to hand tracking and
> pinch. It copies the API, not the speed, so these tests check what the page shows and what it drew,
> never frames per second.

| File | Needs | Proves |
|---|---|---|
| [`lib/xr.ts`](lib/xr.ts) | | the helper any dashboard spec can reuse: `emulateHeadset(page, 'metaQuestPro')` before `page.goto`, then `headsetSession`, `scriptControllersAndHands`, `exitFromHeadset`, and `rendererInfo` (draw calls on every WebGL context, in the shape of three.js `renderer.info.render`: calls, triangles, points, lines) |
| [`spatial/emulator.spec.ts`](spatial/emulator.spec.ts) | Chromium only | the helper on a blank secure page: both profiles offer immersive-vr and immersive-ar, the right controller profiles, hand joints only with `hand-tracking`, selects from trigger and pinch, draw counts, exit |
| [`spatial/diagnostics.spec.ts`](spatial/diagnostics.spec.ts) | a hub (`E2E_HUB_URL`, skipped without) | per profile: Settings › About says "Ready for VR and AR" and links to `/spatial/diagnostics`; each mode enters, draws the 100, 500 and 2,000 marker loads and exits on its own; each mode again with scripted controllers and hands (nothing on the page changes) and an exit from the headset mid-run, reported as interrupted; the page sends no write request in any of them |

Run it: `cd tests/e2e && npm ci && npx playwright install chromium && npx playwright test spatial`
(the hub specs skip without a hub). On a real hub: `E2E_PW_PROJECTS=spatial tests/e2e/harness/run.sh
--backend qemu --no-verify` (`E2E_PW_PROJECTS` picks the Playwright projects; the default stays
`unit golden landing`). CI: [`.github/workflows/xr-emulator.yml`](../../.github/workflows/xr-emulator.yml), on
pull requests that touch the spatial screens or this suite, and nightly.

The emulator proves behaviour, not the device: a real Quest Pro still runs the #803 kit by hand and
its JSON report is attached to the pull request (label `needs:device-proof`).

## CI
[`.github/workflows/e2e.yml`](../../.github/workflows/e2e.yml): on pull requests that touch `core/`,
`dashboard/`, `deploy/`, `cmd/`, `internal/`, `apps/` or `tests/e2e/`, and nightly. Job `unit`
(typecheck, verifier unit tests, shellcheck) and job `golden-path` (KVM enabled by a udev rule, then
`run.sh --backend qemu`). Actions are pinned by commit as listed in `os/versions.lock.yaml`;
`test/unit/test_versions_lock.py` enforces it.

## Run record

### 2026-11-12, Lima, from scratch (Apple-silicon Mac, Lima 2.3.0, arm64)
`tests/e2e/harness/run.sh --backend lima` on a fresh VM (deleted afterwards):

```text
backend: lima
host: Darwin arm64
guest: Debian GNU/Linux 13 (trixie), kernel 6.12.115+deb13.1-cloud-arm64, arm64
install.sh: rc 0 in 46s
playwright: rc 0          16 passed, 8 skipped (the 8 steps above that wait for other streams)
verify.sh: rc 0, Summary: 45 passed, 0 failed, 0 skipped   (incl. "§3 audit file hash chain intact")
total: 150s
```
The approved install of ntfy ran `kubectl apply -k` through the k3s kubectl, and the removal deleted
the namespace, for both the owner's and the agent's requests. That run's `grep -F` for both tokens
over `out/` found nothing, but it could not see inside the HTML report's embedded zip: the report
held the owner token in its `Fill` step titles (fixed in review; see "Secrets" above). To check a
run, unpack the report's embedded zip too, not only the plain files.

### 2026-11-12, QEMU backend, from scratch (the CI path, without KVM)
The `--backend qemu` path was run the way CI runs it, inside a throwaway Debian 13 arm64 Lima VM
standing in for the runner (`apt-get install qemu-system-x86 qemu-utils cloud-image-utils`, then
`E2E_PW_WITH_DEPS=1 run.sh --backend qemu`). That host has no `/dev/kvm`, so the amd64 guest ran
under TCG emulation, which is why it is slow; with KVM on GitHub runners it should be close to the
Lima timings (not yet measured there).

```text
image: debian-13-genericcloud-amd64-20261103-2651.qcow2 (sha512 checked against os/versions.lock.yaml)
guest: Debian GNU/Linux 13 (trixie), kernel 6.12.115+deb13.1-cloud-amd64, amd64
ssh up after 61 s (cloud-init seed, generated key, 127.0.0.1 port forwards)
install.sh: rc 0 in 718s   (first amd64 run of install.sh on record; deploy/README.md had arm64 only)
playwright: rc 0          16 passed, 8 skipped
verify.sh: rc 0, Summary: 45 passed, 0 failed, 0 skipped
total: 971s
```
Not run yet: the workflow itself on a GitHub runner (the branch is not pushed).

Earlier runs on the same day found three problems in the suite itself, all fixed before the run above:
a link name shared by the top bar and the Home page ("Market" vs "Browse the Market"), accessible-name
matching that is a substring by default (cards "Install ntfy" also matched "ntfy"), and the audit
check looking at every action on a reused hub instead of this run's.
