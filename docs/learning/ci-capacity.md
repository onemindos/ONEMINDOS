<!-- SPDX-License-Identifier: Apache-2.0 -->
# CI capacity: why CI queues, and what we changed (CI-09)

**Ties to:** issue [#298](https://github.com/onemindos/ONEMINDOS/issues/298) (CI-09), and [#299](https://github.com/onemindos/ONEMINDOS/issues/299) (CI-10, a local runner) which builds on it. Changes no decision in [`docs/DECISIONS.md`](../DECISIONS.md).

## The short version
CI is the bottleneck for every wave. We used to start most of our 25 pull-request workflows on every push to every PR, drafts included, and never stopped the runs a newer push had made useless. Now a draft runs only four cheap checks, a new push cancels the old run, and the heavy jobs start when a PR is marked ready. Same safety on `main`, fewer wasted jobs.

## What a runner is, and why 20 is the limit
- A **job** is one box of steps in a workflow (for example "run the core tests").
- A **runner** is the machine that executes one job. GitHub lends us hosted runners; each job gets a fresh one and gives it back when it finishes.
- A **concurrency limit** is how many jobs may run at the same moment. The `onemindos` organisation is on GitHub Free: **20 jobs at once** for the whole org, per [GitHub's limits page](https://docs.github.com/en/actions/reference/limits). Job 21 waits in a queue. (GitHub Team would raise that to 60; that is the founder's call, not part of this change.)

On 2026-11-15 the gate measured 88 runs queued and 10 running; an approved PR waited 35+ minutes in the merge queue for a free runner. Six seats push PRs, and a PR can push many times before it is ready.

## What changed

| Change | What it saves |
|---|---|
| **Drafts run only the cheap checks:** `dco`, `hygiene`, `lint`, `unit` (plus the change-fragment check in `ci`). Every other job has `if: ${{ !github.event.pull_request.draft }}` and is skipped. A skipped job takes no runner. | Every push to a draft PR used to start every workflow whose paths matched: core tests, image build, QEMU battery, dashboard, mobile, e2e. Now four small jobs. |
| **`ready_for_review` starts the full set.** Each PR workflow listens to `opened`, `synchronize`, `reopened` and `ready_for_review`. | The heavy jobs run once when the PR is ready, not on every WIP push. |
| **A newer push cancels the older run of the same PR.** Every PR workflow has a `concurrency` group per PR with `cancel-in-progress: ${{ github.event_name == 'pull_request' }}`. | A push 5 minutes after the last one no longer leaves a 60-minute image battery running for code that is already out of date. |
| **Nothing is cancelled on `main`, in the merge queue, nightly or by hand.** Those runs get a group of their own (their run id), and `cancel-in-progress` is false for them. | Before, `ci`, `e2e`, `api-fuzz`, `ci-mobile` and others shared one group per ref with cancel switched on for every event, so two quick merges to `main` could cancel the first one's checks. |
| **One `image` run at a time on `main`** (WO-85, 2026-12-25). The one that runs goes on to its end; of those that wait only the newest stays. Nightly and manual runs keep their own group. | Runs for commits that were already replaced went on side by side on our own build server. Each change ran `image` on its own pull request. The merge queue does not run it, so on `main` some merges in between never get an image of the combined code; the newest run speaks for them. A release is not affected: it builds its own image from its own exact commit. |
| **Informational workflows leave the pull request.** `perf-smoke`, `api-fuzz`, `go-fuzz` and `net-2vm` run on a schedule, on a push to `main` and by hand. A PR runs one only when it changes that workflow's own harness (`test/perf/**`, `core/tests/api_fuzz_check.py`, a `*fuzz*_test.go` file, `test/net/**`, or the workflow file). `security-nightly` and `apps-gate-all` already ran on a PR only for their own files (`os/update/**`, `sdk/tools/ci/**`) and stay as they were. `merge-gate`'s `INFORMATIONAL` list is unchanged. | They never decide a merge, yet the six made 394 PR runs in one week. See the numbers below. |

Numbers to hold us to (the issue asks for them over one working day): runs queued before and after. They are posted on [#298](https://github.com/onemindos/ONEMINDOS/issues/298).

## Why a skipped job is safe: how merge-gate works now
`merge-gate` ([`.github/workflows/gate.yml`](../../.github/workflows/gate.yml), [`scripts/ci-gate.py`](../../scripts/ci-gate.py)) is the one required check on `main`. It waits for every workflow GitHub started for the same commit and fails if one failed. A skipped run counts as passing, so two things must hold:

1. **A draft cannot merge.** GitHub does not let a draft PR into the merge queue. A green gate on a draft only means "the cheap checks passed".
2. **Marking ready starts a new gate that waits for the heavy workflows.** The gate also listens to `ready_for_review`. The old runs of the same commit, made while it was a draft, are ignored: the gate only counts runs created within five minutes before itself. Without that window a gate that looked a moment too early would see only the draft's "skipped" runs and pass before the heavy ones had started.

In the merge queue (`merge_group`), no job is a draft, so every job runs and the gate waits for all of it. Tests: `test/unit/test_ci_gate.py` (a ready PR waits for every workflow, old skipped runs do not count) and `test/unit/test_ci_draft_policy.py` (every PR workflow listens to `ready_for_review`, guards its heavy jobs and cancels only PR runs; a new workflow that forgets fails the unit job).

## The gate that does not wait: trial now, live later (WO-85, 2026-12-25)
**Why.** The gate job above only waits, but it holds one of the 20 free machines while it does. On December 25, 2026 seven of them ran a waiting gate while 22 runs stood in line.

**How it works.** A *commit status* is a small named mark on a commit (`pending`, `success` or `failure`). It needs no machine, and GitHub counts it for a required check just like a job.

1. [`gate-signal.yml`](../../.github/workflows/gate-signal.yml) runs when a pull request is opened, gets a push, is reopened, leaves draft or goes back to draft. It has no rights and decides nothing. It marks the moment and whether the pull request was a draft.
2. [`gate-judge.yml`](../../.github/workflows/gate-judge.yml) starts a short job, a *look*, at the events in the table below. The job looks at all checks of the commit once, writes the status and leaves. It uses the same rules as the waiting gate (`verdict()` in `scripts/ci-gate.py`) and always runs `main`'s code, never the pull request's.
3. The merge queue is not touched. Its own waiting `merge-gate` job is still the last word before `main`, and no status is ever written on a queue commit.

| Event | A look? | Why |
|---|---|---|
| Any event of `gate-signal` | Yes | The pull request opened, got a push, was reopened, left draft or went back to draft. Writes `pending` first. |
| A check ended, and was not skipped | Yes | It may be the last one, or a red one. A cancelled check counts as ended. |
| A check that was started again now runs | Yes | It may take back a green. |
| A label starts the re-check of `ui-quality` | Yes | `gate-signal` does not hear labels. Without this look a green would stay while the re-check runs. |
| A check is created, or runs for the first time | No | It began with an event of `gate-signal`, so the status is `pending` already. |
| A check was skipped | No | It never decides anything. If it ends last, the status stays `pending` (see *A lost event*). |

Until December 25, 2026 every start and end got a look. Of 715 looks that morning 487 were replaced by a newer one while they still waited for a machine. An event without a look takes no machine: GitHub [checks a job's `if` itself and sends the job to a runner only when it is true](https://docs.github.com/en/actions/reference/workflows-and-actions/contexts#example-usage-of-the-github-context). It also cannot replace a look that waits, because its concurrency group is its own.

The looks run on `ubuntu-24.04-arm` as a trial. On December 25 between 10 AM and noon ET, jobs with that label waited 0.1 to 3.4 minutes for a machine (16 jobs), and the looks, then on `ubuntu-24.04`, 13 (the middle). None of those 16 was started by another workflow as the looks are, so it is not proven yet that this makes them faster.

`success` needs every check ended, a run of each that started with the newest of these events, and 45 seconds without a new or restarted one. So the green or skipped checks from before a pull request left draft or was reopened are never enough. A draft stays `pending`. So does anything GitHub does not answer clearly.

**Two steps.** The repository variable `MERGE_GATE_STATUS` holds the name of the status. Only the gate (Legacy AI) sets it.

| Step | `MERGE_GATE_STATUS` | What decides on a pull request |
|---|---|---|
| Trial (now) | missing, empty or `merge-gate-trial` | The waiting job, as before. The status `merge-gate-trial` is there to compare. |
| Live | `merge-gate` | Both: when a job and a status share a required name, GitHub wants both green. |
| Step 2, a later pull request | `merge-gate` | The status alone. `gate.yml` starts only in the merge queue. From here no machine waits. |

**What can lag.** GitHub sends no event at the moment a check is started again, only when it runs. The judge then needs a machine too, also after a label. Until then an earlier `success` stays on the commit, and the pull request can enter the merge queue. For a check that was started again, the waiting gate had the same gap and never closed it: once green, it stayed green. A pull request that goes back to draft turns `pending`, so it is not green when it is made ready again. One that was green, was closed and is reopened on the same commit keeps its green until the judge has looked; the waiting gate turned yellow at once. The commit did pass every check before, but the new runs may not have ended.

Labels: the waiting gate did not hear them at all. Once green it stayed green, even when the re-check of `ui-quality` failed after `visual:accepted` was removed. The judge turns `pending` when the re-check starts and red when it fails.

If GitHub created a check long after the others of the same event, and all others had already ended well for 45 seconds, the status would be green until that check ends. The waiting gate had the same gap and never looked again. In 155 events of December 2026 the runs of one event were created at most 3 seconds apart.

The merge queue is only a partly closed door behind this. It repeats `ci-core`, `ci`, `hygiene`. It does not repeat `brand`, `ci-dashboard`, `ci-deploy`, `ci-desktop`, `ci-mobile`, `ci-onemindd`, `ci-sdk`, `ci-sync-core`, `ci-ui`, `cli-packages`, `e2e`, `image`, `net-mesh`, `reproducible`, `site`, `tailscale-build`, `ui-quality`, `xr-emulator`, so for those the answer on the pull request is the last one.

**A lost event.** If a status stays `pending` although every check has ended: Actions, `gate-judge`, *Run workflow*, with the pull request's number. It judges by the same path.

**The way back.** Set `MERGE_GATE_STATUS` to `merge-gate-trial`. If step 2 has merged, also revert that pull request; the waiting job starts on the revert itself, because a pull request runs its own copy of `gate.yml`. A status already written stays on its commit, so a commit with a wrong live `merge-gate` status needs one new commit.

Tests: `test/unit/test_gate_judge.py`.

## For agents and people
- Open PRs as **draft** while you work; push as often as you like. Mark **ready** when the work is done.
- Do not open a PR ready and then keep pushing: each push restarts the full set (the older run is cancelled, but the new one costs the same).
- Writing a new PR workflow? Copy the pattern from `ci-sdk.yml`: `types` with `ready_for_review`, a `concurrency` block, and `if: ${{ !github.event.pull_request.draft }}` on every job that is not a cheap check. The policy test tells you if you missed one.
- `ci-core.yml` defers the image build and shard planning on draft PRs. Marking the PR ready starts the image build and existing PR shard matrix for matching paths.

## Informational workflows: measured savings (CI-11)
Which workflows never block a merge is the `INFORMATIONAL` set in [`scripts/ci-gate.py`](../../scripts/ci-gate.py): `perf-smoke`, `api-fuzz`, `go-fuzz`, `security-nightly`, `net-2vm`, `apps-gate-all`. They are signals, so they do not need to run on every PR; the schedule and `main` catch a regression a day later at worst.

Measured with `gh run list` over the 7 days before 2026-11-15 (a run's minutes are its wall-clock time from start to finish, cancelled and skipped runs left out; billed minutes on a public repo are free, the point is runner slots):

| Workflow | PR runs in 7 days | Run-minutes on PRs | After this change |
|---|---|---|---|
| perf-smoke | 188 | 4,576 | PR only for `test/perf/**` |
| api-fuzz | 66 | 1,184 | PR only for its checker script |
| net-2vm | 54 | 2,982 | PR only for `test/net/**` |
| go-fuzz | 46 | 747 | PR only for a `*fuzz*_test.go` file |
| **The four changed** | **354** | **9,489** | **about 0 on a normal PR** |
| security-nightly, apps-gate-all | 40 | 568 | unchanged (already limited to their own files) |

That is about 1,350 runner-minutes a day, and 50 PR runs a day, that no longer queue behind the checks that decide a merge. Each run holds 1 to 4 concurrent jobs of the 20 the free plan allows. The effect on queue depth is posted on [#298](https://github.com/onemindos/ONEMINDOS/issues/298) after a working day, with the other numbers.

Trade-off: a PR that breaks the fuzz or perf run is found on `main` the same day, not on the PR. If one slips through often, add the harness path that would have caught it to the workflow and to `INFORMATIONAL_PR_PATHS` in `test/unit/test_ci_draft_policy.py`.
