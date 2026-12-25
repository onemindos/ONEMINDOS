<!-- SPDX-License-Identifier: Apache-2.0 -->
# Permission rules proof: the 30 rules checked on today's Python gateway

**In short**
- **The rule function is right on every combination tried.** `decide()`, the function that answers "yes, wait for a person, or no", gave the expected answer on all 48,168,960 combinations of its input classes. There were 0 mismatches and no unexpected automatic yes.
- **27 of the 30 rules pass, 2 fail, 1 is blocked.** "Pass" means within the limits in the table below, not proven on a live box.
- **Rule 10 fails.** If part of the gateway is missing at startup, some checks read "missing" as "safe", and a request can be approved by a rule when it should wait. A normally started gateway has every part in place, so I did not find a way to reach this in normal use.
- **Rule 6 fails.** In a home with two owners, a "never" set on one owner does not cover the path that changes an app's secret settings. The request still waits for an owner, so nothing runs by itself.
- **Rule 30 is blocked.** The machine-side check is written in Go, and its tests need libraries that are not on this computer. A real check also needs a live machine.
- **First fix to make:** treat a missing part as "stopped" (rule 10).

**Ties to:** D-027, D-028, D-029, D-046 and D-049 in [DECISIONS.md](../../DECISIONS.md). It uses the 30 rules in section 7 of the [reading report](rust-proof-reading-step.md), which is unchanged. This is a proof on the existing Python, not a Rust port.
**Tested at:** `origin/main` = `b0c502ca39b83887022335465fabf813e95c6113`, on 2026-12-24. That is the same commit the reading report used, so there are no differences to list. No product code was changed.
**Update, 2026-12-24 (WO-02):** this report describes the code before any fix. Gaps 1 to 4 are fixed in the pull request that brings this report to `main`, so their six tests now pass. Gap 5 is fixed by WO-03, and its test is back. The test for gap 6 comes back with its own fix (WO-04).
Paths without a folder are under `core/onemind_core/`. Test names without a file are in `core/tests/test_permission_proof_service.py`.

## 1. How it was checked

The expected answers were written first, from the decisions and the design's order, in `core/tests/permission_oracle.py`. That file imports nothing from the gateway and types every list out again. The tests then compare the real function with it.

The order of the steps is the same in both, because the design sets that order. So there is a second, order-free check: 23 plain safety statements, such as "a physical request is never approved automatically". Each one counts how often its condition really happened.

The check can fail. Five deliberately broken versions of the function were each caught.

Layers:

| Layer | What was run |
|---|---|
| Pure function | The real `decide()` on every combination |
| Startup and wiring | A gateway built in the test, with lookups failing, empty or missing |
| Owner rule matching | Risk table, closed rules, remembered rules |
| Action service | Filing, approving, Stop, replay, states, audit lines |
| Web API | A few requests through the in-process test client |
| Host enforcement | Not run (see rule 30) |

Every effect was a recorder that only counts calls. The new service tests also fail if anything opens an internet connection.

## 2. The numbers

| Set | Combinations | Yes | Wait | No | Mismatches | Seconds |
|---|---|---|---|---|---|---|
| Raw: one value per class, everything combined | 48,168,960 | 1,440 | 3,075,960 | 45,091,560 | 0 | 367 |
| Reachable: what the gateway can build | 1,403,136 | 584 | 150,086 | 1,252,466 | 0 | 55 |
| Members: every single value of each class | 265,636 | 9,084 | 93,312 | 163,240 | 0 | 11 |

**Raw count.** 14 yes/no facts give 16,384 combinations. Times 3 kinds of requester, 5 action types, 7 risks, 7 modes, 2 deny values and 2 rule values (2,940) gives 48,168,960. All were tested.

**Why one value per class is enough.** The function only asks which class a value is in. The members set checks that claim: all 14 "gives access" types, every type in the risk table, and odd or empty values. Each was tried plain and with every one or two yes/no facts flipped. That set does not try every member with three or more flips.

**What was left out of the reachable set, and why:**
- Missing scope: the web routes refuse it before the function runs (`permissions/decide.py`, note on step 4). It is tested in the raw set.
- Unknown risk text: turned into "none" earlier. Unknown mode: turned into the default or "ask" earlier.
- Motion lockout without a physical request, and automation paused for anything but an automation: the engine does not read them then.
- "Exposed" without "tainted", and accepted risk for anything but `app.start`: the engine cannot build these.
- Sealed settings outside `app.configure`, and a licence problem outside app installs. I give the licence one type, `app.install`; `app.update` behaves the same.

The set is a little wider than reality on purpose. For example it keeps bypass mode, which cannot be switched on today. My earlier estimate was 1,128,960; the counted number replaces it.

**Safety statements (raw set). None was broken.**

| Rule | Statement | Times tested |
|---|---|---|
| 2 | No rule means no automatic yes | 24,084,480 |
| 3 | Physical is never automatic | 24,084,480 |
| 5 | A hard-floor item is never automatic | 47,817,728 |
| 5 | Destructive or actuate is never automatic | 13,762,560 |
| 5 | Secrets are never automatic | 24,084,480 |
| 5 | Opening a network path is never automatic | 24,084,480 |
| 5 | Giving access is never automatic | 9,633,792 |
| 5 | A licence that is not green is never automatic | 24,084,480 |
| 6 | A deny always refuses | 24,084,480 |
| 7 | Locked always refuses | 6,881,280 |
| 8 | Unknown risk always refuses | 13,762,560 |
| 9 | Ask, locked or unknown mode is never automatic | 20,643,840 |
| 10 | Floor settings off is never automatic | 24,084,480 |
| 10 | Motion lockout refuses physical | 12,042,240 |
| 10 | A missing scope refuses | 24,084,480 |
| 11 | An untrusted clock is never automatic | 24,084,480 |
| 12 | No owner passkey is never automatic | 24,084,480 |
| 17 | Outside text is never automatic unless accepted | 18,063,360 |
| 17 | Acceptance helps only `app.start` | 28,901,376 |
| 18 | AI never makes a file share | 3,211,264 |
| 19 | Radio transmit is never automatic | 9,633,792 |
| 24 | Agents stopped refuses every AI request | 8,028,160 |
| 24 | Automation paused refuses automations | 8,028,160 |

**One thing to know.** `decide()` alone says yes to a `sensitive` request when it is told a rule covers it (152 reachable cases). It trusts that input. The limit "rules cover only read and write" is held by the action service and the rule store instead. The tests show both hold, even against a rule store that says yes to everything.

## 3. The 30 rules

"Existing" means a test file that was already in the repo and passed in this run.

| # | Rule | Source | Layer | Test | Result | Limits |
|---|---|---|---|---|---|---|
| 1 | An agent never acts as owner | `auth.py:90-92, 129-130` | Service, API | `test_only_a_person_with_the_owner_role_is_an_owner` (70 pairs), `test_agent_owner_and_others_have_different_authority` | Pass | Synthetic accounts |
| 2 | Only an owner, or an owner's rule, approves | `actions.py:1446` | Pure, service, API | Same authority test; "no rule" statement | Pass | |
| 3 | Physical needs an owner each time | `actions.py:764-765`, D-027 | Pure, service | `test_only_read_and_write_can_ever_be_automatic`; existing `test_physical_actions` | Pass | No real device |
| 4 | An automation never asks for physical, destructive or actuate | `automation/registry.py:168-176` | Rule matching | `test_an_automation_may_never_ask_for_physical_destructive_or_actuate` | Pass | Types known at test time |
| 5 | No mode or rule approves a floor item | `permissions/decide.py:100-106` | Pure, service | Six statements above | Pass | |
| 6 | A deny beats every yes | `permissions/decide.py:94-95` | Pure, service, API | `test_a_deny_and_a_lock_beat_a_yes_and_are_written_down`; gap 5 | **Fail** | Pure function passes; one filing path skips it |
| 7 | Locked refuses everything | `permissions/decide.py:92-93` | Pure, service | Same test; existing `test_permission_modes` | Pass | |
| 8 | Unknown risk is refused | `permissions/decide.py:98-99` | Pure, rule matching | Raw and members sets | Pass | |
| 9 | Unknown mode means always ask | `permissions/decide.py:107` | Pure | Raw and members sets | Pass | |
| 10 | A safety fact that cannot be read uses the stricter answer | `permissions/engine.py:58-64` | Startup, wiring | 10 failing lookups pass; gaps 1 to 4 | **Fail** | Lookups that raise an error are handled well; missing or empty ones are not |
| 11 | Untrusted clock: nothing automatic | `permissions/decide.py:108-109` | Pure, wiring | Statement; failing clock lookup | Pass | No real clock fault |
| 12 | Before an owner passkey, no rule approves and nothing loosens | `permissions/decide.py:112-113`, D-028 | Pure, wiring, modes | `test_a_fresh_box_approves_nothing_by_itself`; 432 mode changes | Pass | D-046 changes what counts as proof; see U-3 |
| 13 | Rules cover only read and write | `automation/registry.py:19, 161-162` | Rule matching, service | `test_the_higher_risk_always_counts_for_every_type_and_stored_class` | Pass | Not held by `decide()` itself |
| 14 | Four types are never under a rule | `automation/registry.py:132-133` | Rule matching | Same test | Pass | |
| 15 | The higher of the two risks counts | `automation/registry.py:96-107` | Rule matching | Same test; existing `test_risk_table` | Pass | |
| 16 | One type has one risk class | `automation/registry.py:92-93` | Rule matching | `test_one_type_has_one_risk_class` | Pass | |
| 17 | A request after outside text waits, except an accepted `app.start` | `permissions/floor.py:56-60` | Pure, service | Two statements; `test_outside_text_waits_even_with_a_yes`; existing taint tests | Pass | |
| 18 | AI never makes a file share by rule or mode | `permissions/floor.py:67-68`, D-017 | Pure | Statement | Pass | No Samba run |
| 19 | Radio transmit waits | `permissions/floor.py:42-43`, D-024 | Pure | Statement | Pass | Goes by the type's name; no such type is in the risk table today |
| 20 | An agent never changes a mode | `permissions/modes.py:134-135` | Modes | `test_who_may_change_a_mode_every_mode_pair_and_requester` | Pass | |
| 21 | Only the owner loosens, never their own | `permissions/modes.py:148-151` | Modes | Same test; `test_the_owner_has_no_mode_and_never_loosens_their_own_requests` | Pass | |
| 22 | The owner has no mode | `permissions/modes.py:140-142` | Modes, engine | Same owner test | Pass | |
| 23 | Only the owner removes a deny | `permissions/denies.py:134-136` | Service | Deny test above | Pass | |
| 24 | Agents stopped: every AI request refused | `permissions/decide.py:86-87` | Pure, service, API | `test_stopping_agents_refuses_agents_and_plugins_and_nobody_else`; four Stop scopes | Pass | Needs the Stop service in place (gap 2) |
| 25 | Remember never makes a wider rule than shown | `permissions/remember.py:111-135` | Rule matching | `test_a_remembered_rule_is_the_request_and_nothing_more`; 512 closed-rule cases; existing `test_approve_remember` | Pass | |
| 26 | A phone key makes only a dated, fully fixed rule | `permissions/remember.py:144-175` | Rule matching | `test_a_phone_key_makes_only_a_dated_fully_fixed_rule` (72 cases); existing phone tests | Pass | No real phone |
| 27 | An override needs a person's request, never malware or a missing scan | `override.py:92-100, 111-117` | Service | Existing `test_owner_override` only | Pass | No new test; open PR #2402 works near this |
| 28 | Only people hold approve or admin scopes | `scope_rules.py:80-90` | Service | `test_no_scope_that_approves_or_administers_goes_to_anything_but_a_person` | Pass | |
| 29 | A finished action never moves again | `ledger.py:40-45, 357-360` | Service | `test_every_move_between_states_is_the_contracts` (81 pairs) | Pass | SQLite only, not PostgreSQL. Gap 6 is a separate identity problem |
| 30 | The gateway alone decides; machines only add a "no" | D-029, `internal/jobs/policy.go:206` | Host | Existing `test_fabric_policy` passed on the Python side; Go tests not run | **Blocked** | Needs the Go libraries, then a live machine |

**Totals: 27 pass, 2 fail, 1 blocked, out of 30.**

## 4. Baseline failures

All are ordinary failing tests in `core/tests/test_permission_proof_known_gaps.py`. None is skipped or marked as expected. The six were predicted from reading and confirmed by running: 6 gaps, 8 failing tests.

| Gap | Smallest example | Expected | Actual | Can it happen in normal use? |
|---|---|---|---|---|
| 1 | A new permission engine whose lookups were never set; an agent asks for something a rule covers | Wait or no | Yes | Not found: `test_startup_replaces_every_permissive_default` shows startup sets them all |
| 2 | The agent Stop service is missing | Counted as stopped | "Not stopped", yes | Not found: startup creates it |
| 3 | A Stop, pause or lockout lookup answers nothing (3 tests) | Counted as on | Counted as off | Not found: today's lookups answer true or false |
| 4 | The action service has no permission engine | Wait | Yes | Not found: startup sets it |
| 5 | Two owners. One sets "never" for the other's changes. The other files an app settings change with secrets | No | Stored, waiting for an owner | **Yes**, with two owners. Tested at the service, not the web route |
| 6 | An agent and a person share the id `hermes` and use the same request key | Conflict | The person gets the agent's stored request back | Only if two accounts share an id. Nothing runs twice |

Causes: gap 1 `permissions/engine.py:40-56`; gap 2 `routers/permissions.py:102-108`; gap 3 `permissions/engine.py:59-64`; gap 4 `actions.py:1280, 1337`; gap 5 `actions.py:1051-1091`, which never calls the gate; gap 6 `actions.py:1407, 2106`, which compare the id without the kind.

## 5. Where decisions and code disagree

These are open questions, not part of the 30. The stricter behaviour stays in place.

- **U-1, app installs by rule.** D-028 allows a rule for a named, verified app install for up to 30 days. The code never allows it (`automation/registry.py:19, 161`).
- **U-2, bypass mode.** D-027 and D-028 describe it. The code refuses to switch it on (`permissions/modes.py:130-131`).
- **U-3, password instead of passkey.** D-028 says nothing is loosened before the owner has a passkey. D-046, which is later, lets a password-only owner's password count. The code follows D-046 (`routers/permissions.py:85`, `identity/service.py:2107-2122`). So rule 12 now means "before the owner has a passkey, or a password that D-046 accepts". Its wording should be updated. This one is the looser reading, and the founder chose it.

## 6. First fix to recommend

**Make "missing" mean "stop" (gaps 1 to 4).** It comes first because it is the only group where the wrong answer is an automatic yes.
- The engine's starting values become the strict ones.
- An empty answer from a safety lookup counts as "on".
- A missing Stop or automation service counts as stopped.
- An action service with no engine approves nothing by rule.

**Regression check:** the six tests for gaps 1 to 4 turn green, `test_startup_replaces_every_permissive_default` stays green, and the regressions in section 7 stay green. Tests that build an engine by hand may need its lookups set. I have not tried the fix.

**Next:** send the secret-settings path through the same gate (gap 5), then compare kind and id on replays (gap 6).

**Overlap:** open PR #1322 changes `permissions/`, `actions.py` and `automation/`, and has conflicts with `main`. Agree the order with it before fixing. The file `test_permission_proof_known_gaps.py` is red on purpose, so it should land together with the fixes. I found no open PR doing an exhaustive proof; three open PRs have more than 100 files (#1322, #2197, #2305), and I could not list all their files.

## 7. What was run

A local development environment: Apple M2 Max, Python 3.12.16 (the project asks for 3.13), SQLite. Every command ran from `core/` with `PYTHONPATH=$PWD PYTHONDONTWRITEBYTECODE=1 nice -n 20 taskpolicy -b`, one job at a time.

| Command | Result | Time |
|---|---|---|
| `python tests/permission_enumerate.py raw --limit 98` (timing chunk) | Clean | 15 s |
| `python -m pytest -p no:cacheprovider -q -n 2 tests/test_permission_proof_{pure,service,known_gaps}.py` | 57 passed, 8 failed | 2 min 15 s |
| `python tests/permission_enumerate.py raw` | 0 mismatches | 6 min 9 s |
| `python tests/permission_enumerate.py reachable`, then `members` | 0 mismatches | about 1 min 10 s |
| Regressions A: decide, modes, physical, override, risk table, remember (3 files), stored taint | 506 passed | 3 min 17 s |
| Regressions B: standing paths, plan binding, policy revisions and wildcards, automation, pending lifetime | 103 passed | 2 min 43 s |
| Regressions C: password approvals, approval auto, MCP scopes, kill switch, actions (5 files), audit | 152 passed | 3 min 14 s |
| Regressions D: Stop, fabric policy, tainted input, action properties | 69 passed | 2 min 50 s |
| Regressions E: identity levels, audit (4 files) | 103 passed | 2 min 16 s |
| `GOPROXY=off go test ./internal/jobs` | Blocked: libraries missing, downloads kept off | 1 s |

Regressions total: 933 passed, 0 failed, 0 skipped. Regression commands used the same pytest options.

**Load:** the one-minute load was 2.85 before the start and peaked at 6.27 during the new tests, just into the yellow band. The jobs after that stayed at two workers or one process; the readings between them were 2.2 to 4.2. It was 2.64 after the last job, with no job left running. Load was sampled every 10 seconds.

## 8. Proved, estimated, and not known

- **Proved by running:** the counts in section 2, the tests in sections 3 and 4, and the regressions in section 7.
- **Judged by reading:** which combinations are reachable, and that gaps 1 to 4 cannot happen in a normally started gateway. The startup test supports that second point but does not cover a crash halfway through startup.
- **Needs a live machine:** rule 30, real sign-in keys, real devices, radio, file shares, a real clock fault, and a restart in the middle of an action.
- **Not covered:** PostgreSQL, several gateway processes at once, and web routes beyond the few used here.
