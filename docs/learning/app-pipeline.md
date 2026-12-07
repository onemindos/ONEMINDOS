<!-- SPDX-License-Identifier: Apache-2.0 -->
# The app pipeline: apps that keep themselves up to date

**Why this exists.** On 2026-12-06 the founder asked that the Market never be the bottleneck: "an automated and native way to pull the latest images, plus updates and rollback, and be able to add a lot more apps without the stress of managing them." That day apps failed to install because the app side was manual:
- `scan.json` files were refreshed by hand. Some were dated 2026-11-21, older than the box's 7-day rule ("nothing unscanned runs", `core/onemind_core/scan.py`), so installs were refused.
- Image digests were pinned by hand.
- Failing scans went unnoticed (Vaultwarden, Actual Budget, Uptime Kuma).
- The nightly catalogue scan still read `release/next`, a branch retired on 2026-12-04 that stopped changing on 2026-11-29. Every nightly result described an old catalogue.

This lesson explains the pipeline that replaces that hand work. It builds on lesson 10 ([the scan gate and install sandbox](10-app-pipeline-scan-gate-sandbox.md)) and on [why app gates left OS pull requests](why-app-gates-left-os-prs.md).

## Words used here

- **Image, tag, digest.** An image is the packaged program a container runs. A *tag* (`1.37.5`) is a human name, and its owner can move it to other bytes. A *digest* (`sha256:4fe1…`) is the hash of the exact bytes and never changes. OneMind pins both (`name:tag@sha256:…`): the tag tells you the version, and the digest makes the scan true for what actually runs.
- **Multi-arch index.** One digest that points at one image per CPU type. Most apps must have `amd64` (PCs, the Dell) and `arm64` (Raspberry Pi, Jetson).
- **Floating tag.** A tag such as `latest` or `edge` that moves on every upstream push. The pipeline never follows one: you could not say which version you run.
- **The app gate.** `sdk/tools/app-gate` checks the licence, the pins and archs, CVEs (Trivy), malware (ClamAV), signatures (cosign) and non-root. It then installs the app on a throwaway k3s cluster, waits until it is ready, probes its web port and removes it. It writes `scan.json`.
- **Signed catalogue.** The list of apps a box may install, signed with the catalogue's own TUF keys (`catalogue-publish.yml`, `internal/update/catalog.go`). Boxes fetch it every 6 hours.

## What runs every day

| When (UTC) | Workflow | What it does |
|---|---|---|
| 03:23 | `.github/workflows/app-refresh.yml` | For every app, finds the newest upstream tag its version policy allows, pins it by digest, runs the full gate on it, and opens **one** pull request with the apps that passed. |
| 04:17, and after each merged app change | `.github/workflows/catalogue-publish.yml` | Scans every app at `main`, builds the signed catalogue release, and opens or updates an `app-broken` issue for each app whose current version fails. |
| 06:47 | `.github/workflows/ci-apps.yml` (nightly) | The full gate over every app at `main`, reported only. It never holds an OS merge. |

### The refresh, step by step

1. **Plan** (`sdk/tools/app-refresh plan`). For each app, `crane ls` lists the upstream tags. Only tags that follow the app's policy count (next section). The planner takes the newest one at or above today's version and checks with `crane` that its index has every arch in `spec.archs`. If the newest is missing `arm64`, it tries the next newest, up to five. It never goes down a version. A tag that still has today's name but a new digest is an upstream rebuild, often a security fix, and counts as a change too.
2. **Refresh**, one job per app with a newer pin, six at a time, each on its own runner and k3s cluster. `app-refresh apply` rewrites the pin in `manifests/*.yaml`. When the app's own image moved, it also rewrites `metadata.version` and `metadata.upstream`, with the release date taken from the upstream GitHub release. If there is no such release, the date becomes `UNVERIFIED`, which caps the tier at community until a person confirms it. Then the unchanged gate runs with `--smoke --tier write`.
3. **Pull request** (`app-refresh collect`). The refresh jobs ran third-party images, so the collector trusts only a short list of files from them: the app's existing manifests, `onemind.app.yaml`, `scan.json` and `README.md`. It also checks that `scan.json` says pass and that the new pin is really in the files. It writes those files and the status file `apps/_status/refresh.json`, then opens one pull request labelled `app-refresh` and closes the previous open one.
4. **Issues.** Each app whose newer version failed gets its `app-broken` issue (next sections).

**Why one pull request per run, and not one per app?** One review and one CI run per day fits the landing standard ("land in trains") and the GitHub runner budget (about 20 jobs at once on the Free plan). One app failing never holds the others back, because a failing app is simply left out of the pull request and keeps its old pin. A reviewer can still remove one app's files from the pull request. Each run makes a new branch and closes the old pull request, because nothing here may force-push.

**The pull request is reviewed and merged like any app change.** It never merges itself. Pull requests opened with the workflow's default token do not start other workflows (a GitHub rule). With the secret `ONEMIND_BOT_TOKEN` set, ci-apps runs on the refresh pull request. Without it, the merge coordinator starts CI by hand.

## Version policy: what "newest allowed" means

Every app gets a safe default with no extra lines in its manifest:
- **Same shape as today's tag.** `1.37.5` follows `X.Y.Z`. `2.5.12-rootless` follows `X.Y.Z-rootless` and never jumps to the root image. `v1.6.2-ls374` follows `vX.Y.Z-lsN`. A build hash such as the `626105eec` in `2026.11.11-626105eec` may change, but it is not a version number.
- **Same major version as today.** A new major (`2.0.0` after `1.x`) often breaks data. The status file shows it as *held* so a person can decide. Date or build numbers (a first number of 100 or more, such as `2026.11.2` or `261029`) have no major version, so they have no upper limit.
- **Helper images move only their last number.** A database, cache or extension image next to the app's own (Valkey `9.1.3-trixie`, Immich's `postgres:14-vectorchord0.4.3-pgvectors0.2.0`) may go to `9.1.4-trixie`, never to `9.2.0-trixie`, and never changes its extension versions by itself. The install test starts on an empty volume, so it cannot prove that old data still opens; a bigger move is a `track` line a person writes. The app's own images are the ones whose tag is `metadata.version` (or the first `track` entry).
- **A pin changed by hand is rescanned.** When `scan.json` does not describe the images that are pinned (Copyparty and Hermes Agent on 2026-12-06), the refresh gates today's pins again even with no newer version, and commits the fresh scan if it passes.

An app can say more in `spec.updates` (checked by `validate-apps` check 14):

```yaml
spec:
  updates:
    channel: stable
    automerge: none
    track:            # which images the refresh moves, and how; the first is the app's own image
      - {image: docker.io/vaultwarden/server, tags: '^(\d+)\.(\d+)\.(\d+)$', range: '^1'}
    health: {path: /alive}          # the install test and the box probe this path instead of /
    dataVolumes: [vaultwarden-data] # the claims that hold the app's data (snapshot before an update)
    auto: false                     # may a box update it without a person? (see "On the box")
```

- `tags` is a regular expression a tag must match in full. Its `(\d+)` groups are the version numbers.
- `range` is comparators that must all hold: `>=1.2`, `<2`, `=3.1.0`, `^1.37` (same major), `~1.37` (same minor).
- With `track`, images not listed keep their pin. Use this for a database sidecar you want to move by hand.
- `validate-apps` refuses a policy that would match a floating tag, that today's pin does not follow, or that names an image the app does not run.

Apps whose versions are dates written like `26.11.0` (year 26, month 11) need `range: '>=26.11'`. Otherwise "same major" would stop them at the end of the year. Actual Budget and Memos carry that line.

## When something fails

- **A newer version fails the gate:** the old pin stays. `apps/_status/refresh.json` says `broken`, with the reason, and the app's issue gets a "Newer upstream version" section.
- **The version that runs today fails the nightly scan:** the same issue gets a "Version that runs today" section. The box already refuses to install an app without a passing scan.
- **One issue per app**, titled `app-broken: <id>`. The body is edited in place, with no daily comment spam. The issue closes by itself when both sections are clear.
- **The policy cannot be followed** (a floating `latest` tag, a pin off its own pattern, no image for an arch): the state is `manual`, with the reason. This needs a person to add a `track` line, not an issue.
- **The status file states:** `current` (nothing newer allowed), `update-ready` (in the open refresh pull request), `broken`, `manual`, and `error` (the registry could not be read). Each entry keeps the day its state began, so the file only changes when something changes.

## How to add an app

You write **one folder, `apps/<id>/`, and only one file in it needs your judgment:** `onemind.app.yaml`.
1. `python3 -I sdk/tools/app-scaffold OWNER/REPO` writes the folder from primary sources: the manifest, the Kubernetes files, the image pinned by digest, and the icon. It writes `UNVERIFIED` wherever it could not confirm a fact.
2. You fix the `UNVERIFIED` facts and, if the defaults are wrong for the app, add a `track` line, a `health` path and the `dataVolumes`.
3. Open the pull request. CI gates the app once. From then on, the daily refresh keeps its pin, `scan.json` and README current, and the nightly catalogue scan watches the version that runs.

You never pin a digest or refresh a `scan.json` by hand again. Images OneMind builds itself (`ghcr.io/onemindos/…`) are kept current by `app-factory.yml` instead. `renovate.json` describes the same job for Renovate, but the Renovate app was never installed on this repository; the refresh workflow is the active path.

## Publishing: the catalogue on its own cadence

The signed catalogue is built every night and again whenever a change to an app's pins or manifest lands on `main`, such as a merged refresh pull request. It does not wait for an OS release: boxes pick it up within 6 hours. Signing waits for the catalogue key ceremony (the repository variable `ONEMIND_CATALOGUE_PUBLISH`). Until then, each build is kept as a run artifact.

## On the box (built, and what is left)

Already on `main`:
- The box's market watcher (`core/onemind_core/appstore/upstream.py`) sees when the signed catalogue has new bytes for an installed app. It files an `app.update` request as `automation:market-watch`; it only ever asks.
- A standing approval (F-6, `core/onemind_core/automation/policies.py`) can approve patch updates of verified apps inside a maintenance window. The update policy knobs (`automation/updatepolicy.py`: cool-off, same major only, back-off after failures) only ever hold an update back.

In review in the alpha-4 train: single-app rollback ([#1734](https://github.com/onemindos/ONEMINDOS/pull/1734)). It adds the pre-update data snapshot, the health watch after an update, and the owner's "when an updated app stays unhealthy" setting (`after_update_unhealthy: rollback`).

**Automatic app updates (app pipeline step 4, in the alpha-4 train).** One switch on the update policy page: "Update apps automatically from the OneMind catalogue". It is off by default. Here is what happens when the owner turns it on:
- **One standing approval.** The box creates it through the owner's normal step-up; under D-046 the password counts. It is not a bypass, and it is listed (and can be ended in one tap) under Standing approvals. It names only two box automations: `automation:market-watch` filing `app.update`, and `automation:app-health` filing the code-only `app.rollback` of an update this rule made.
- **Only `auto: true` apps.** It covers an installed app only when its signed catalogue entry says `auto: true`. `catalogue-build` copies `auto`, `health` and `dataVolumes` from `spec.updates` into `index.json`; an app shipped in the OS image is read from its manifest.
- **What it never covers:** a blocked tier, a failing or stale scan, a system app updated with the OS, anything the update policy holds back (cool-off, same major only, back-off), an app with no kept release to roll back to, or an app that declares `dataVolumes` when no data snapshot can be taken. Those updates wait in Approvals as before.
- **Timing.** The market watch files the update only while the maintenance window is open. A request filed outside the window would wait for a person, because a rule only looks at a request once.
- **Health check.** The update runs with #1734's data snapshot. For the owner's `unhealthy_minutes`, the box then watches the app's pods and `GET <health path>`.
- **Automatic rollback.** If the app stays unhealthy, the rollback runs by itself. It puts back code and settings; the data stays as it is, and the snapshot is kept for the owner.
- **Notifications.** The owner gets one per update: updated, put back and why, or did not update and why.
- **Who can turn it on.** Only the owner. Agents get 403. CLI: `onemind apps autoupdate on|off|status`.

## Check yourself

1. Why does the pipeline pin a digest when it already knows the tag?
2. An app is pinned to `postgres:16.16-trixie` and upstream publishes `17.0-trixie` and `16.17-alpine`. Which one does the refresh pick, and why?
3. A newer version fails its install test. What happens to the app on boxes, in the status file and on GitHub?
4. What has to happen before a box updates an app with no person involved?
