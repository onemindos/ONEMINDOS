# Instructions for AI agents working in this repo

## The prime directive: push OneMind OS forward
**Everything you do here must move OneMind OS development forward.** Research, docs, code, reviews and answers all count only if they feed the build.
- **Tie each output to a build step:** a requirement ID (`docs/REQUIREMENTS.md`), a decision (`docs/DECISIONS.md`, Z-xx in `research-output/26-…`), a milestone or gate (`research-output/20-PLAN-180-DAYS.md`), or a workstream in the build brief (`research-output/30-NEXT-ULTRACODE-BUILD-BRIEF.md`).
- **Save it in the repo:** useful explanations go into `docs/learning/` or the relevant brief, not only into chat.
- **Build on founder decisions; don't reopen them.** If evidence contradicts one, flag it with sources and leave the decision to Zeus. Also flag any file that conflicts with a decision, so nothing gets built in the wrong direction.
- **Prefer the next shippable step over more analysis:** something that runs, a test that passes, or a kit Zeus can run on hardware.

## Locked founder decisions (read before building)
- **D-001 to D-040** in [docs/DECISIONS.md](docs/DECISIONS.md) (there is no D-030). Read the newer ones before touching their area:
  - D-016 and D-018: the desktop (wallpaper, windows, dock) is the one front door. D-026 amends D-018: Backstage is kept and runs on OneMind after the OS is stable.
  - D-017: Samba file sharing is built in. D-015: Kanidm runs as a host service on the hub.
  - D-019 and D-020: Secure Boot (`efi` route, signed UKIs) and disk encryption (TPM by default, passphrase opt-in).
  - D-027 and D-028: permission modes and gateway defaults (approve in advance, bypass only for low-risk digital actions, physical actions keep a person, biometric step-up). D-029: the gateway decides, NATS enforces and carries.
  - D-031: the first key ceremony runs on YubiKeys.
  - D-034 to D-040 (D-038 is not used; D-032 and D-033 are in open PRs): simple sign-in; OneMind's own apps (D-035); **open data export for every app, forever (D-036)**; sharing between hubs (D-037); community apps (D-039); mobile OS, import and cloud connectors later (D-040). **D-041: the desktop is built from Spaces and kits.** Building an app? Start at [docs/apps/README.md](docs/apps/README.md) (Reminders is the template).
- **Base OS (D-007, Z-38 = b, 2026-11-11): Debian 13 is the shipping base.**
  - Ubuntu 26.04 is a light CI hedge only.
  - Jetson runs NVIDIA L4T (dev kits).
  - Industrial is RHEL-family bootc, in year 2.
- **The stack:** own read-only image, RAUC A/B with health-gated rollback, k3s, NATS, restic, plugin sockets E1–E10, and the capability gateway. **AI never actuates without human approval.**

- **Language architecture:** Follow [D-049](docs/DECISIONS.md#d-049--onemind-language-architecture) when choosing a language or proposing a migration.

## Continuing work (read first in a new session)
- **[docs/leap/ROADMAP.md](docs/leap/ROADMAP.md)** is the order of work (alpha, standing tasks, later) and **[docs/leap/PIPELINE.md](docs/leap/PIPELINE.md)** how it is tested and released.
- **[docs/leap/STATUS.md](docs/leap/STATUS.md)** is the board: what is done, in review and left.
- **[docs/leap/ALPHA-CHECKLIST.md](docs/leap/ALPHA-CHECKLIST.md)** lists what a `v0.1.0-alpha` still needs.
- **[docs/leap/AGENT-QUEUE.md](docs/leap/AGENT-QUEUE.md)** is how agents pick, claim, build and hand in issues: the `owner:`, `wave:`, `area:` and `agent-ready` labels, the definition of done (real data only, tests, DCO sign-off), and the Opus review before merge.
- **[docs/leap/BUILDER-BRIEFING.md](docs/leap/BUILDER-BRIEFING.md)**: read first before any OS or gateway change; the checklist of mistakes reviewers keep sending back.
- Historical (2026-11-12, kept for the record, do not follow): `docs/leap/HANDOFF.md`, `CONTINUE.md`, `NEXT-WAVE.md`.
- **No robotics work until OneMind has a robot** (founder, 2026-11-14): issues labelled `parked` are not started.

## Branches and landing
- **Branch from `origin/main` and open the PR with base `main`** (`release/next` is retired, last change 2026-11-29). See "How work lands".
- **Merge commits only.** To catch up, merge `origin/main` into your branch.
- **Write `Refs #n`, never `Closes #n`.** Issues are closed by hand once the work is truly done.
- **Informational CI workflows** are listed in `INFORMATIONAL` in `scripts/ci-gate.py`: `api-fuzz`, `go-fuzz`, `perf-smoke`, `net-2vm`, `security-nightly`, `apps-gate-all`, `restore-drill`. The merge gate reports them and never waits on or fails for them. On a pull request each one runs only when the PR touches that workflow's own harness paths (for example `core/tests/api_fuzz_check.py`, `test/perf/**`, `test/net/**`, `test/restore-drill/**`) or its workflow file; otherwise they run on pushes to `main` (api-fuzz, go-fuzz, perf-smoke and net-2vm, on their own path filters), nightly or weekly or monthly on a schedule (api-fuzz, go-fuzz, security-nightly, apps-gate-all, restore-drill), by hand, and api-fuzz also in the merge queue. The `nightly` workflow is not informational: it runs on a schedule or by hand only and never on a PR. Replay an api-fuzz seed with `gh workflow run api-fuzz.yml -f seed=N`. The apps CI runs only on changed apps. Runner routing is set by the repo variables `LOCAL_RUNNER` and `MQ_RUNNER` (see [docs/learning/self-hosted-runner.md](docs/learning/self-hosted-runner.md)).

## How work lands: one change, one gate (founder, 2026-12-24)
Every agent (Claude, Codex, GPT, Hermes or any other) follows this. It replaces "parallel trains and quick merges" of 2026-12-03. Merges were on hold from 2026-12-20; from 2026-12-24 they go through this gate.
- **Builders build. One gate merges.** A builder takes one work order or issue, makes one small change on its own branch and opens one pull request. The gate is Legacy AI, the founder's coordinator (founder, 2026-12-24): it checks every pull request and merges it. Builder agents never merge, never push to `main`, never bypass protection and never change repository settings.
- **One change per pull request.** No trains and no bundles: each change has its own pull request and the gate reads it on its own. Tests come in the same pull request.
- **Finished changes may share one round of checks (founder, 2026-12-25).** Only the gate does this, and only with changes it has already passed one by one. It joins their branches with merge commits in one pull request titled "Joined round", which names each of them and holds nothing else; if two of them conflict, it says how that was settled. Every check runs in full on the joined commit, none is dropped. When it merges, each change's own pull request shows as merged. If the round fails, the gate finds the change that caused it, takes it out and runs a new round without it. Changes to sign-in, permissions or other security code of the gateway, and changes to signing or releases, always go alone.
- **Look before you build (founder, 2026-12-12).** Check that no pull request, open, draft or recently merged or closed, already covers the work, and name the ones you checked in the new pull request.
- **What the gate needs.** The five required checks (`dco`, `hygiene`, `lint`, `unit`, `merge-gate`) pass on the pull request's latest commit, the branch is up to date with `main`, and the change does what was asked and nothing else. A real failure means a fix. A flaky failure is run again, never skipped. No test is weakened, skipped or deleted to get green.
- **Protection stays on.** Nobody turns off enforcement on `main` to merge. The quick merge of 2026-12-03 is withdrawn.
- **Merge commits only.** Never squash, never rebase, never force-push. The repository allows merge commits only (2026-12-24). To catch up, merge `origin/main` into your branch.
- **Fix it properly (founder, 2026-12-12).** A fix is designed into the image, not patched at run time, and it adds a short plain-words note on how that part works.
- **Docs fast lane (founder, 2026-12-05).** A PR that changes only documentation (the allow-list in `scripts/docs_only.py`: `docs/**` text and pictures, `.md` in `research-output/`, `research/`, `context/`, top-level `.md` files and `changes/` fragments, and no other file mentions them; `CLAUDE.md`, `AGENTS.md` and `README.md` are on the list but other files mention them, so they always get full CI) gets `lint` and `unit` reported as success in seconds on GitHub-hosted ("docs only: skipped"); `dco`, `hygiene`, the change-fragment check and `merge-gate` still run for real. One non-doc file means full CI as before.
- **Sign-in and box-screen changes (founder, 2026-12-13, after the box-screen bypass #2330 caused by #1853).** A PR that touches how the box signs people in or starts its screen (greetd, auto-login, the desktop session or its autostart, the `onemind-desktop` launchers, the kiosk, the screen lock: swaylock, its PAM file and `screenlock`; or the unlock and auth endpoints) needs two things. (1) Before merge: a written security review in the PR that answers "what can a person at the screen, or on the LAN, do before signing in?", plus a boot-lock check on an R530 VM booted from the PR image with a display. (2) Before that build is released to the real boxes: the same locked-at-boot check on the Latitude over KVM. The release does not go out if it fails.

## How OneMind is tested and released: the live pipeline (founder standard, 2026-12-05)
Full text: [docs/leap/PIPELINE.md](docs/leap/PIPELINE.md). Order of work: [docs/leap/ROADMAP.md](docs/leap/ROADMAP.md) (alpha first, then the standing tasks, then later items).
- **Two rings.** Every release goes to the **lab** ring first (an R530 VM, CI VMs and, during development, the Dell Latitude 5540 by founder decision 2026-12-12, where AI may act freely), then to the **live** ring (the founder's own Dell once moved back to live, R530 production VM, phone, desktop app and other joined devices) only after it stayed healthy in the lab. On live devices AI reads only; any change goes through owner approval.
- **The bug loop.** A live problem gets a `live-bug` issue → AI pulls the redacted diagnostics bundle (`onemind system diagnostics`) from the real device → reproduces it in the lab → writes a test that fails before and passes after → fixes it in its own PR → sends it to Legacy AI for review and merge → releases lab, then live. The issue closes only when the founder's device runs the fix.
- **Updates, never reflash.** After the alpha install the Dell is never reflashed: OS by signed RAUC A/B updates with automatic rollback, apps through k3s, phone and desktop apps through their own signed updates. A change that would force a reflash needs a written migration path and the founder's yes first.
- **The daily-task suite** (PIPELINE.md lists the ten tasks) runs every night on the lab ring and on every release candidate, across box, dashboard, phone and desktop. A red task opens a `live-bug` issue.
- **Features still land**, but fixes come first and a feature lands only when the founder picks it and the daily-task suite stays green. Small releases, about weekly. CI machines and the R530 run only for real fixes.
- **One image first:** `x86_64-efi` for the Dell. Other boards get their own bug passes later.

## Engineering: where code lives and how to build it
Run every command from the repo root. On a Mac, install the tools once:
`brew install uv go node@22 gitleaks shellcheck` (Go 1.26, Node 22, Python 3.12 comes through uv), plus Docker Desktop (or a Lima VM: `brew install lima`) for container builds. Before `make test`, follow [the Mac developer loop](docs/learning/mac-dev-loop.md#native-tests-no-docker-or-vm-needed) to create and activate an isolated Python environment and install `requirements-dev.txt`; system Python does not supply PyYAML. Image assembly and release scripts need a Linux build environment, such as the Lima guest; native unit tests need neither Docker nor a VM.

| Part | Code | Check it with (what CI runs) |
|---|---|---|
| Gateway (Python, FastAPI) | `core/` | `make -C core test`; PostgreSQL + NATS: `make -C core test-integration` (needs Docker) |
| Node daemon and `onemind` CLI (Go) | `cmd/`, `internal/` | `gofmt -l cmd internal`, `go vet ./...`, `go test -race -count=1 ./...` |
| SDKs, OpenAPI, schemas | `sdk/` | `make -C sdk check-stale` (the committed spec matches `core/`, the SDK code generates), `make -C sdk test` |
| Dashboard (React) | `dashboard/` | `cd dashboard && npm ci && npm run lint && npm run typecheck && npm test && npm run build` |
| Design system | `ui/` | the same five npm commands in `ui/` |
| Mobile app (Expo) | `mobile/` | `cd mobile && npm ci && npm run typecheck && npx jest --ci` |
| Desktop app (Tauri) | `desktop/` | `cd desktop && npm ci && npm run check:ui && (cd src-tauri && cargo test --locked)` |
| Mac client (Swift, spike) | `desktop-mac/` | see [desktop-mac/README.md](desktop-mac/README.md) (Xcode; macOS only) |
| Website (Astro) | `site/` | `cd site && npm ci && npm run check && npm run build` |
| Tips | `tips/` | `./tips/author check` ([tips/README.md](tips/README.md)) |
| Lab kits (real hardware) | `lab-kits/` | scripts Zeus runs on hardware; see each kit's README |
| Apps (Market) | `apps/` | `python3 -I sdk/tools/validate-apps`, `python3 -I -m unittest discover -s sdk/tools/tests` |
| Install and compose bundle | `deploy/` | `python3 -I deploy/check-pins.py`, `python3 -I deploy/verify/tests/test_verify.py -v` |
| Unit and acceptance suites | `test/unit/`, `test/acceptance/`, other `test/*` (net, perf, restore-drill, ...) | `python3 -I -m unittest discover -s test/unit` (run the whole suite; see the briefing) |
| End-to-end (Playwright) | `tests/e2e/` | see `.github/workflows/e2e.yml` |
| OS image, boot, RAUC | `os/`, `test/qemu/` | `make image BOARD=x86_64-efi`, then `make battery BOARD=x86_64-efi UPTO=T5` (Linux with KVM; on a Mac, CI's `image` workflow runs it) |
| Repo-wide | everything | `make lint`, `make test`, `python3 -I scripts/changes.py check`, `make hygiene` (gitleaks + hygiene greps) |

**Rules that keep the code clean** (the full definition of done is [docs/leap/AGENT-QUEUE.md §4](docs/leap/AGENT-QUEUE.md)):
- **Never export `GIT_DIR` or `GIT_WORK_TREE`.** In a linked worktree use `git -C <worktree> ...`. Git commands run with them set (`git worktree`, `git config`) can write the work tree into the shared `.git/config`, which then redirects every other worktree and sends commits to the wrong folder. `scripts/git-guard.sh` fails when they are set ([docs/learning/mac-dev-loop.md](docs/learning/mac-dev-loop.md#guard-against-committing-into-the-wrong-checkout)).
- **Use the generated client.** Dashboard and app code call the gateway through `@onemind/sdk` (`sdk/ts`), never hand-written API types. Change the API in `core/`, then run `make -C sdk gen` and commit only the spec `sdk/openapi/onemind-v1.json`; the generated SDK code is not committed (CI-16), and a fresh clone runs `make -C sdk gen-code` once before building.
- **Read [docs/leap/BUILDER-BRIEFING.md](docs/leap/BUILDER-BRIEFING.md) before an OS or gateway change** (read-only root, `/data` writes, systemd sandboxing, pre-registered QEMU checks).
- **Wire it up.** A feature is reachable from a mounted route, a dashboard screen or the `onemind` CLI in the same PR, or the PR says why not. No new mock backend.
- **Tests in the same PR,** one issue per PR, under about 600 changed lines unless the PR is labelled `large`.
- **One change fragment per PR:** `changes/<branch-with-dashes>.md` ([changes/README.md](changes/README.md)). `CHANGELOG.md` and `docs/leap/STATUS.md` are filled from the fragments, never edited in a feature PR.
- **Sign off every commit** (`git commit -s`) and open the PR with the template in `.github/pull_request_template.md`. `.github/CODEOWNERS` requests the reviewer.

## Which brief to follow
- **Build brief (OneMind OS core v0):** [`research-output/30-NEXT-ULTRACODE-BUILD-BRIEF.md`](research-output/30-NEXT-ULTRACODE-BUILD-BRIEF.md), including its founder override box.
- **Research missions (done, for background):** [RESEARCH-MISSION.md](RESEARCH-MISSION.md) (output in `research-output/` on branch `research/ultracode-foundation`) and [RESEARCH-MISSION-02-ONE-MIND-FABRIC.md](RESEARCH-MISSION-02-ONE-MIND-FABRIC.md) (how every machine joins one OneMind; output in `research-output/fabric/` on branch `research/one-mind-fabric`).

## Rules
- **Debian first (standing founder rule, 2026-12-06, made stronger 2026-12-26).** Founder: "we dont want to be fighting debian we want to expand it and leverage it." OneMind extends Debian; it does not rebuild it. This holds for every feature, not only the OS layer.
  1. **Look first.** Before any code or design, check what Debian 13 has: a package, or a feature of systemd or the kernel. Take the first that does the job: already in the image; another package from Debian 13 `main` for both chips (name each one, recommends are off); our own code only when neither fits, kept small and built on Debian's library.
  2. **Debian does the work, the gateway decides and logs, OneMind shows it.** A package that is installed but not reachable from OneMind is unfinished work: connect it before building anything beside it.
  3. **Do not work against it.** No second program for a job a Debian one already does on the same screen, no patched copy of a Debian program, no way around its settings files. Use its own settings, drop-ins and interfaces.
  4. **Say it.** Every order and every pull request has a part "Debian": what was looked at with versions, what does the work, what we write, and for own code one sentence why nothing in Debian fits. A pull request without it, or one that builds by hand what a package does, is sent back.
  5. **Our own on purpose:** what must also run on a phone, an iPad or another computer (the pages, dock and Spaces), and what Debian has no counterpart for (the gateway's permissions, approvals and STOP). File sync is a founder decision of 2026-12-25 (own engine, although Debian has Syncthing). Use pinned upstream releases for k3s, RAUC, NATS and Headscale when Debian lacks the required version. For the mesh client, OneMind builds its hardened client from pinned upstream Tailscale source under D-044. Another exception needs the founder's yes, written in docs/DECISIONS.md.
- Do not edit `docs/` or `context/` except proven factual fixes (separate `fix(docs):` commits with evidence) or founder-requested decision and learning entries.
  - This does not clash with the status table: feature PRs never edit `docs/leap/STATUS.md` or `CHANGELOG.md`; they add a `changes/` fragment, and the `changes-collect` job writes both files.
- No guessing: cite primary sources; label UNVERIFIED.
- Proven competitors first (Home Assistant OS, umbrelOS, Olares): copy patterns, never code from licenses that aren't Apache-compatible.
- This repo is public: never commit secrets, private IPs, personal data or local host paths. Run gitleaks before pushing.
- Push at the end of every wave so no work lives only on one machine. Never force-push.
- Zeus is learning OS engineering: explain the "why" in plain language and define terms.
