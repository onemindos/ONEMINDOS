<!-- SPDX-License-Identifier: Apache-2.0 -->
# Rust proof, reading step: the rule book and 100 real gateway fixes

**In short**
- The **rule book** is the gateway code that answers "may this happen?". It is 1,267 lines in 10 files. The part that only thinks (facts in, answer out) is 373 lines, or 658 with two helpers.
- **Is it ready to be tested as one piece?** The core is: one function, `decide()`, called from one file. The whole answer is not: some rules still sit outside it, mainly in `actions.py` and `automation/policies.py`.
- I read 100 real fixes, half in the security path (group 1), half elsewhere (group 2).
- **Rust would have stopped, by itself:** group 1: 4 of 50 (8%). Group 2: 2 of 50 (4%).
- **A strict type check on today's Python would have stopped:** group 1: 0 of 50, with 2 I cannot tell. Group 2: 0 of 50.
- Another 7 in each group (14%) only if the Rust were designed a certain way. Python can use most of those designs too.
- 75 of the 100 fixes were wrong rules or logic. A language does not catch most of those.
- Five of Rust's six are caught when a request is read, and only one by the compiler. One reader judged all of this, so treat the numbers as rough.

**Ties to:** [D-049](../../DECISIONS.md) (language architecture). D-049 is decided and this report does not reopen it. It gives evidence for the "map first, small pilot" step.
**Read at:** `origin/main` = `b0c502ca39b83887022335465fabf813e95c6113`, after `git fetch origin`, on 2026-12-24. All `file:line` references in Part A are at that commit. Paths without a folder are under `core/onemind_core/`.
**Tools used:** reading, `git`, `wc`, `grep`, a small call-site counter built on Python's `ast` module, `pytest --collect-only`, and pyright 1.1.411 (a Python type checker) in strict mode on five files. No tests, builds or images were run and no code was changed.

---

# Part A: the rule book

## 1. What is in, what is out, and why

Rule used: a file is **in** if its job is to decide. It is **out** if its job is to fetch, store, carry out or display.

### In

| File | Lines | What it decides | Goes in | Comes out | Pure? |
|---|---|---|---|---|---|
| `permissions/decide.py` | 120 | Approve, wait for a person, or refuse | `Facts`: 21 fields (lines 38-65) | `Decision`: outcome, reason, step, via, floor (68-74) | **Yes** |
| `permissions/floor.py` | 71 | Which "hard floor" items a request hits. The hard floor is what no mode or rule may approve on its own | 10 plain values (46-48) | A list of item names, in fixed order | **Yes** |
| `automation/registry.py` | 182 | The risk class of a request, and whether a rule or automation may cover it | Type name, parameters, stored risk | A risk name, or the reason why not | **Yes, but** it reads two tables that fill up at start-up: `TYPES` (30) and `PHYSICAL` (139) |
| `scope_rules.py` | 90 | Whether a permission name is valid, and which kind of caller may hold it | A scope string and a kind | The string, an error, or yes/no | **Yes** |
| `permissions/remember.py` | 195 | Whether "approve and remember" is allowed, and the narrowest rule it makes | The request, the person's choices, the time | A reason why not, a rule, a level, a hash, a sentence | **Yes**: the time is passed in (111) |
| `permissions/denies.py` | 149 | Whether an owner's "never" rule matches | Principal, type, risk, physical | The id of the first match | **Mixed**: the loop at 72-79 is pure |
| `permissions/modes.py` | 204 | Which mode applies, and who may loosen it | Caller, name, new mode | `tighten`, `loosen`, `same`, or an error | **Mixed**: 52, 68-69 are pure; 126-155 mixes rules and lookups |
| `permissions/clock.py` | 83 | Whether the box's clock can be trusted | Now, the latest time seen, a sync file | A reason, or nothing | **No**, except one comparison (75) |
| `permissions/engine.py` | 161 | Nothing itself. It gathers the facts and calls `decide()` | The request | A `Decision`, or a 403 | **No** |
| `permissions/__init__.py` | 12 | Nothing | | | n/a |

**Sizes** (measured with `wc -l`): decide + floor + registry = **373**. With `scope_rules.py` = 463. With `remember.py` = **658**. All ten files = **1,267**, which is 1.0% of the 124,324 lines in `core/onemind_core`.

### Out

| Piece | Lines | Why it is out |
|---|---|---|
| `physical.py` | 113 | A stored on/off switch, the motion lockout (84-87, 101-113). Its state enters the rule book as the fact `motion_lockout` |
| `override.py` | 148 | An approval-time check that needs the app catalogue, the scan record, the audit log and a sign-in proof (102-128). Its malware rule (92-100) is pure and could move later |
| `approvalcard.py` | 56 | Pure, but it describes the card a person sees. One line is a rule: when a hold is needed (19-21) |
| `stop.py` | 451 | A service that freezes apps and machines. Its matching rules (79-116) decide what a Stop covers, but they sit on database rows |
| Approval guards in `actions.py` | part of 2,241 | Physical (761-779), tainted (1341-1361), plan-bound (1364-1377) and licence (1655-1674) checks. They need the signed-in person, their proof and a freshly drawn plan |
| State changes of an action | `ledger.py:40-45`, 354-368 | The table of allowed moves is pure, but each move is a "change it only if it is still in this state" database update. The database gives the safety, not the table |
| `automation/policies.py` | 876 | Decides whether an owner's rule covers a request (757-823). It mixes pure matching (195-238) with the database, time windows and use counts |

**The two that are close calls** are the rule matching in `automation/policies.py` and the approval guards. They do answer "may this happen?". Leaving them out makes a clean first piece, but it also means a Rust rule book would not hold every rule.

## 2. Is it pure? The lines that reach outside

| File | Reads or writes |
|---|---|
| `decide.py`, `floor.py`, `scope_rules.py`, `remember.py` | None found |
| `registry.py` | Global tables only: written at 91 and 143, read at 78, 90, 101, 113, 152-156, 168-172 |
| `denies.py` | Database 64, 69, 128, 137. Clock 127. Audit 131, 143, 148 |
| `modes.py` | Database 83, 102, 122. Clock 121. Lookups 114, 140, 143, 152 |
| `clock.py` | Setting 48. Database 55, 62. Clock 69. File 73. Audit 82 |
| `engine.py` | Ten replaceable lookups 40-54, called at 69-110. Audit 129 |

## 3. The door: what the rest of the gateway calls

**The narrow door: one function, two call sites.**

```python
decide(f: Facts) -> Decision      # permissions/decide.py:85
```

It is called only at `permissions/engine.py:127` (before a request is stored) and `:141` (after it is stored). Those two are reached from `actions.py:1338` and `actions.py:1282`.

**The wide door: everything the "in and pure" files offer.** Counted with the `ast` script and checked with `grep`. Calls between the rule book's own pure files are left out. Tests are left out.

| Function | Signature | Call sites | Where |
|---|---|---|---|
| `decide` | `(Facts) -> Decision` | 2 | `permissions/engine.py:127, 141` |
| `radio_transmit` | `(str) -> bool` | 1 | `automation/policies.py:395` |
| `effective_risk` | `(type, params, stored) -> str or None` | 5 | `actions.py:1182, 1234`; `appstore/kitinstall.py:439`; `permissions/engine.py:140` (twice) |
| `risk_of` | `(type, params) -> str` | 7 | `actions.py:800`; `automation/engine.py:651`; `automation/policies.py:441`; `identity/service.py:2533`; `identity/verification.py:157`; `taint_store.py:199, 201` |
| `known` | `(type) -> bool` | 6 | `actions.py:800`; `automation/policies.py:767`; `identity/levels.py:180`; `identity/service.py:2533`; `identity/verification.py:156`; `taint_store.py:197` |
| `policy_may_cover` | `(type, params, stored) -> str or None` | 6 | `actions.py:514, 810, 2169`; `automation/policies.py:403, 770, 771` |
| `automatable` | `(type, params) -> str or None` | 3 | `automation/engine.py:291, 498, 652` |
| `fileable` | `() -> set of str` | 2 | `automation/engine.py:294, 296` |
| `register_feature` | `(type, risk, *, automation) -> None` | 1 | `actions.py:726` |
| `mark_physical` | `(type) -> None` | 1 | `actions.py:725` |
| `parse_scope` | `(str) -> str`, or an error | 3 | `catalog.py:100`; `identity/scopes.py:66`; `plugins/auth.py:70` |
| `allowed_for_kind` | `(scope, kind) -> bool` | 6 | `catalog.py:101`; `agent_discovery.py:111, 301`; `agent_teams.py:50`; `identity/service.py:464, 1905` |
| `base_of` | `(str) -> str` | 1 | `identity/scopes.py:75` |
| **Subtotal** | 13 functions | **44** | |
| `remember.py`: `why_not`, `narrowest_rule`, `required_level`, `phone_key_refusal`, `rule_sha256`, `summary`, `summary_sha256` | requests and rules as plain dictionaries | 11 | `identity/service.py:2179, 2186, 2218, 2219, 2243, 2250, 2255, 2266, 2289, 2555, 2581` |
| **Total** | 20 functions | **55** | |

`floor_items()` has no caller outside the rule book (`decide.py:100`, `remember.py:102`). Constants are also read directly: `GRANTS_ACCESS` (`identity/levels.py:170`, `automation/policies.py:395`), `SMB_TYPES` (`automation/policies.py:395`), `PHYSICAL` (`permissions/engine.py:148`), `BASE_SCOPES` (`identity/scopes.py:24`).

**Data that crosses:** `Facts` and `Decision` (flat: text, yes/no, optional text, one list of text); type and scope names; a `params` dictionary of any JSON; for `remember.py`, whole requests and rules as JSON dictionaries. The first group is easy to carry between languages. The last group is not (see the wall, item 6).

**Same name, different thing:** `ai_policy.decide` (`ai_policy.py:62`) decides what an app shows to AI. It is not this rule book.

## 4. The wall it still needs

Listed, not made. "Wall" means the rule book gets facts and returns a decision, and touches nothing else.

1. **Break the import circle.** `registry.py:15` imports `ActionType` from `actions.py`, only for `fileable()` (180-182). Pass that list in.
2. **Move one constant.** `floor.py:31` imports `ACCEPTABLE_RISK_TYPES` from `taint.py:73`. Put it in `floor.py`.
3. **Make the risk table a value.** `TYPES` and `PHYSICAL` are global and change at start-up (`actions.py:725-726`). Hand a finished table to the rule book instead.
4. **Split three mixed files.** `denies.match`: load rows, then match (69-79). `clock.check`: read, then compare (69-77). `modes.check_change`: look up four facts, then decide (126-155).
5. **Bring stray rules inside, or write down that they stay out:**
   - A request whose plan opens a **named internet range** waits for a person. Only `actions.py:1298` knows this. `Facts` has no field for it, so `decide()` can say "approve" where the gateway then waits.
   - The motion lockout is checked twice: `actions.py:748-751` answers 409, `decide()` step 1 leads to 403.
   - Taint and open paths are checked again after `decide()` (`actions.py:1294-1297`). That is deliberate backup (`floor.py:4-7`).
   - If no engine is attached, both checks are skipped (`actions.py:1280, 1337`). The engine's own default lookups also allow (`engine.py:40-54`) until `routers/permissions.py` wires them. A wall should start from "no".
6. **Fix the exact bytes `remember.py` hashes** (`canonical`, 82-87). A second language must write the same JSON bytes, including decimals and non-English text, or valid approvals will be refused.
7. **Give kinds, modes and risks one fixed list each.** They are plain text today (`Facts.kind`, `mode`, `risk`). `AI_KINDS` is written twice (`decide.py:35`, `floor.py:39`).
8. **Decide what step 4 is for.** Every caller leaves `scope_ok` at yes, so step 4 never fires (`decide.py:55-59`, `actions.py:1335-1336`).

## 5. The tests that judge it

Counted with `pytest --collect-only -q` in a local development environment (Python 3.12; the project asks for 3.13 in `core/pyproject.toml`, so CI's count could differ). **Collected, not run.**

"Unchanged" means: would run as written if Rust sat behind the same Python names, types and tables. This is from reading.

| File (`core/tests/`) | Tests | What it judges | Unchanged? |
|---|---|---|---|
| `test_permissions_decide.py` | 372 | `decide()` directly: 363. Through the web API: 9 | Yes, if `Facts`, `MODES`, `RISKS`, `GRANTS_ACCESS` keep their names. One of the 363 is a random-case test of 3,000 examples (95-107) |
| `test_permission_modes.py` | 16 | Modes and who may change them | Yes; it patches Python wiring that would stay in Python |
| `test_physical_actions.py` | 17 | Physical requests, lockout, hold, card | Yes, if `registry.PHYSICAL` stays readable (222) |
| `test_owner_override.py` | 33 | Owner override | Yes; that code stays in Python |
| `test_ai_policy_decide.py` | 87 | **Not this rule book.** It tests `ai_policy.decide` | Not affected |
| `test_mcp_scope_escalation.py` | 6 | An agent cannot widen its own rights | Yes |
| `test_route_scope_registration.py` | 33 | Every route names its scope | Yes |
| `test_route_authz.py` with `sec_policy.py` | 9,772 | Every route against every kind of caller | Yes. It judges the routes, and only a little of `decide()` |

Other files that judge the rule book more closely than some of the above: `test_risk_table.py` 9, `test_identity_levels.py` 71, `test_automation.py` 53, `test_stored_taint.py` 16, `test_approve_remember.py` 15, `test_remember_open_keys.py` 15, `test_policy_revisions.py` 14, `test_approve_remember_phone_key.py` 13, `test_standing_paths.py` 12, `test_password_approvals.py` 12, `test_plan_bound_approval.py` 11, `test_policy_wildcards.py` 9, `test_approval_auto.py` 6, `test_pending_lifetime_and_rules_list.py` 4.

**These would need care:** `test_risk_table.py:41-48, 94-101`, `test_plan_bound_approval.py:143-146` and `test_stored_taint.py:270` read or patch `registry.TYPES` or `policy_may_cover` in place. They work only if those stay Python objects and the Rust side sees the change.

**What this says:** 363 tests judge the core and nothing else, in one file. That is a good base for comparing two versions.

## 6. The questions it can be asked

For a later random-case generator. From `Facts` (`decide.py:38-65`).

| Field | Values |
|---|---|
| `principal` | Any text. Never changes the answer |
| `kind` | `agent`, `plugin`, `automation`, `person`, `node`, anything else. The core only tells apart: agent or plugin, automation, everything else |
| `action_type` | Any text. Five groups matter: grants access (14 names, `floor.py:33-37`), file share (1), radio transmit (a pattern, 43), `app.start`, everything else |
| `risk` | `read`, `write`, `sensitive`, `destructive`, `actuate`, none, unknown text |
| `mode` | `locked`, `ask`, `remember`, `auto`, `headless`, `bypass`, unknown text |
| `deny`, `rule` | None, or an id that is copied to the answer |
| 14 yes/no fields | `physical`, `tainted`, `exposed`, `network_paths`, `sealed`, `licence_green`, `agents_stopped`, `motion_lockout`, `automation_paused`, `scope_ok`, `clock_trusted`, `floor_settings_on`, `owner_passkey`, `accepted` |

**Distinct cases (estimate):** 2^14 yes/no × 3 kinds × 7 risks × 7 modes × 2 deny × 2 rule × 5 type groups = **about 48 million**. With all six kinds it is 96 million. Leaving out what cannot happen gives **about 1 million** (estimate: 5 free yes/no facts, 5 taint combinations, 3 motion combinations, 4 kinds, 7 type groups, 7 risks, 6 mode-and-rule pairs, 2 deny). Either way, every case could be checked instead of a random sample.

**What cannot happen in today's gateway:**
- `scope_ok` is never no (`decide.py:55-59`).
- `exposed` or `accepted` without `tainted` (`engine.py:86-101`).
- `motion_lockout` without `physical`, or `automation_paused` unless the kind is automation (`engine.py:106-107`).
- `sealed` unless the type is `app.configure` (`engine.py:103`).
- `licence_green` no, unless the type is `app.install` or `app.update` (`routers/permissions.py:131-135`), or the lookup itself fails (`engine.py:104`).
- `rule` empty, except in `headless` mode before storing (`engine.py:79-85`).
- Mode `bypass`: it cannot be set yet (`modes.py:130-131`).
- A physical type asked for by an automation or a rule (`actions.py:722-724`).

A test should still ask these. A wall must hold when a caller makes a mistake.

`registry`, `scope_rules` and `remember` take free text and JSON, so their cases cannot be counted. They need random JSON, not a full list.

## 7. What must always be true

| # | Rule | Where |
|---|---|---|
| 1 | An agent can never act as an owner | `auth.py:90-92`, 129-130 |
| 2 | Only an owner, or an owner's rule, approves | `actions.py:1446` |
| 3 | A physical action needs an owner each time: never a rule | `actions.py:764-765`; `registry.py:152-153`; `floor.py:51-52`; D-027 (`docs/DECISIONS.md:244`) |
| 4 | An automation never asks for a physical, destructive or "actuate" action | `registry.py:168-176`; `actions.py:722-724` |
| 5 | No mode and no rule approves a hard-floor item | `decide.py:100-106` |
| 6 | A "never" rule beats every "yes" rule | `decide.py:94-95` comes before 116 |
| 7 | `locked` refuses everything from that principal | `decide.py:92-93` |
| 8 | A request with no known risk is refused | `decide.py:98-99`; `engine.py:158` |
| 9 | An unknown mode is treated as "always ask" | `decide.py:107`; `modes.py:88, 92` |
| 10 | If a safety fact cannot be read, the stricter answer is used | `engine.py:58-64, 71-75, 93-97, 104-110`; `actions.py:741-746` |
| 11 | With an untrusted clock, nothing is approved automatically | `decide.py:108-109` |
| 12 | Before the owner has a passkey, no rule approves and nothing is loosened | `decide.py:112-113`; `modes.py:152-154`; D-028 (`docs/DECISIONS.md:254`) |
| 13 | A rule covers only `read` and `write` requests | `registry.py:19, 161-162` |
| 14 | Four types never fall under a rule, whatever their risk | `registry.py:132-133, 156-157` |
| 15 | The risk used is the higher of the table's and the stored one | `registry.py:96-107` |
| 16 | One type has one risk class. A second value stops registration | `registry.py:92-93` |
| 17 | After reading outside text, an agent's request waits for a person. The one exception: `app.start`, with a live rule that accepts the risk | `floor.py:56-60`; `taint.py:73`; `actions.py:1294, 1308` |
| 18 | An AI never creates a file share by rule or mode | `floor.py:67-68` |
| 19 | Radio transmit always waits for a person | `floor.py:42-43, 65-66`; D-024 |
| 20 | An agent never changes a mode, not even its own | `modes.py:134-135` |
| 21 | Only the owner loosens a mode, and never their own | `modes.py:148-151` |
| 22 | The owner has no mode, so the owner cannot be locked out | `modes.py:140-142`; `engine.py:114-117` |
| 23 | Only the owner removes a "never" rule | `denies.py:134-136` |
| 24 | While agents are stopped, every agent and plugin request is refused | `decide.py:86-87` |
| 25 | "Approve and remember" never makes a rule wider than the choices the person was shown; a changed rule is refused | `remember.py:111-135`; `identity/service.py:2289` |
| 26 | A phone key makes only a dated rule, with every parameter fixed | `remember.py:144-175` |
| 27 | An override needs a request made by a person, and never covers malware or a missing scan | `override.py:92-100, 111-117` |
| 28 | An agent, plugin, automation or machine never holds an admin or approval scope | `scope_rules.py:53, 80-90` |
| 29 | A finished action never moves again | `ledger.py:40-45, 357-360` |
| 30 | The gateway is the only place that decides. Machines may only add a "no" | D-029 (`docs/DECISIONS.md:271, 276`); `internal/jobs/policy.go:32` |

**Where code and decision differ today (for Zeus, not changed):**
- D-028 allows a rule for a named `app.install` for up to 30 days (`docs/DECISIONS.md:257`). The code allows none, because `app.install` is `sensitive` (`registry.py:31`) and rules stop at `write` (19). The code is stricter.
- D-028 also describes a sandboxed bypass (261). It is not built (`modes.py:130-131`).

## 8. Written again elsewhere

| Where | What it repeats | Difference from the hub |
|---|---|---|
| Desktop app, `desktop/src-tauri/src/approvals.rs:125-133` | When an approval needs a passkey | Says destructive and actuate always need one. The hub can also accept a typed password for actuate (`identity/levels.py:162`, D-045). The app then sends the person to the browser, so it is stricter, not looser |
| Desktop app, `approvals.rs:206-214` | Do not approve if the plan changed | Same as the hub's check |
| Phone, `mobile/src/lib/approvals.ts:41-43` | The same passkey rule | Same difference. The phone also has the password path |
| Phone, `approvals.ts:50-52` | Which risks a phone key covers | A copy of the hub's **default**. If the owner changes the table, the phone guesses wrong and must retry (it does, 153-159) |
| Phone, `mobile/src/ui/HoldButton.tsx:12-14` | When to hold the button | **Differs.** The phone also asks for a hold on `actuate`. The hub does not unless the action is physical (`approvalcard.py:19-21`) |
| Phone, `approvals.ts:37`, `mobile/src/screens/ApprovalsScreen.tsx:52` | What `actuate` means | **Differs.** The phone says "Moves a device". On the hub `node.wake` is `actuate` and not physical (`core/tests/test_physical_actions.py:218-223`) |
| Dashboard, `dashboard/src/data/adapters.ts:240-241` | Nothing | Uses the hub's own answer. This is the good pattern |
| Go, `internal/jobs/policy.go:45, 206-231` | Refuse moving jobs while stopped | Same word list as `fabric_policy.py:64`, kept by hand. It judges by the first word of the job name, not the hub's `physical` mark. D-029 wants this second check |
| Go, `sdk/schema/devicecard.go:141` and Python `sdk/tools/applib/devicecard.py:87` | When to hold | Same rule as the hub, written three times. The risk table comes from one shared schema |
| Go, `internal/plugin/validate/blocks.go:189`, `compare.go:185-192` | A plugin job may not call a destructive tool | A different, smaller scale (write, destructive) |
| Hub itself, `lifecycle.py:54` | The risk of app actions | A second risk table. A test keeps the two equal (`test_risk_table.py:41-44`) |

I found no second copy of `decide()` or of the hard floor in any other language. The apps repeat small display and sign-in rules only. The SDK client code is generated, so it holds no hand-written copy (`CLAUDE.md`, "Use the generated client").

**What sharing would give:** a Rust rule book could be used directly by the desktop app. The phone, dashboard and Go code would each need their own bridge. For the two phone differences, reading the hub's `approval.hold` and `approval.physical`, as the dashboard does, would work with no Rust.

## 9. Size of the build step

**Every number here is an estimate.**

| Item | Estimate | Based on |
|---|---|---|
| Lines to port, core only | 373 Python lines → 400 to 700 Rust lines | Measured Python size; the rest is judgement |
| Lines to port, with scopes and remember | 658 Python lines → 700 to 1,200 Rust lines | Same. `remember.py` is the riskiest part (exact JSON bytes) |
| Python binding | 1 function first (`decide`), up to 20 for the wide door. 100 to 250 lines | Part A.3 |
| Wall changes in Python first | 100 to 250 changed lines | Part A.4, items 1 to 4 |
| Comparison code | 80 to 150 lines, plus tests | See below |

**Where it could live:** `core/rulebook/`, a new folder beside `core/onemind_core/`:

```text
core/rulebook/
  Cargo.toml          no network, database or async libraries
  rust-toolchain.toml same version as desktop/src-tauri (1.99.1)
  src/lib.rs          Facts, Decision, decide
  src/floor.rs  src/risk.rs  src/scopes.rs
  python/             the thin binding, kept apart from the rules
  tests/              the full table of cases
```

Rust is already in the repo in two places: the desktop app, and a small shared library for the Mac client that is called from another language through a binding (`desktop-mac/core-ffi/`). Neither is in the gateway. There is no Rust-to-Python binding in the repo today (`grep` for `pyo3` and `maturin` found none). PyO3 with maturin is the usual pair, but that is **unverified** here, including against the pinned Python 3.13 image.

**Building for ARM64 and AMD64 without touching the image build:**
- `core/Dockerfile` has no Rust step, and CI already builds it for both chips with `docker buildx` (`.github/workflows/ci-core.yml:263-264`).
- In the lab, use a separate Dockerfile that starts from the finished gateway image, adds the built package, and is never published. Run the same two-platform command there.
- Building both on one AMD64 machine uses emulation for ARM64. That is slow but simple. Not tried here: **unverified**.
- `scope_rules.py` also runs outside the gateway, in the app checker (`sdk/tools/validate-apps` loads `catalog.py`, which uses it at 100-101). Moving it to Rust would give that tool a new package to install. This is a reason to leave scopes out of a first step.

**Smallest place for the comparison ("shadow mode": both versions answer, the old one still decides):** `permissions/engine.py`, at the two calls on lines 127 and 141. Replace `decide(...)` with one helper that:
1. gets the Python answer;
2. asks Rust the same question, and catches every error;
3. on a difference, counts it and logs both answers without the principal's name;
4. always returns the Python answer.

One file changes, and every request passes through it. This proves only the narrow core. It does not prove the rules listed in section 4, item 5.

**Before any shadow run,** the roughly 48 million cases in section 6 could be checked offline with both versions. That would say more than weeks of live traffic, because real use only touches a few of them.

---

# Part B: 100 real fixes

## 1. Population

```sh
git log origin/main --full-history --no-merges --since=2026-11-01T00:00:00Z \
  --format='%H%x09%s' -- core/onemind_core
```

Keep subjects that start with "fix", in any case. Result: **435 commits**. (Without `--full-history` it is 430. With merges and without `--full-history` it is 437.)

## 2. Sample

- **Group 1, rule book or security path:** 154 of the 435. A fix is in this pool if it touches `permissions/`, `identity/`, `recovery/`, `hostgrants/`, `automation/registry.py`, `automation/policies.py`, the scope, action, approval, stop, taint, sign-in, request-door, scan, placement or audit files, or their routes.
- **Group 2, everything else:** 281 of the 435.
- **Method:** each pool sorted by full hash, then `random.Random(20261224).sample(pool, 50)` in Python 3.12.16. 50 from each, 100 in total. All 100 were read.
- Group 1 is over-represented on purpose, so do not average the two groups into one gateway number.

<details><summary>The exact pattern for group 1 (paths under <code>core/onemind_core/</code>)</summary>

```text
permissions/ | identity/ | recovery/ | hostgrants/ | automation/(registry|policies).py |
(scope_rules|physical|override|approvalcard|stop|stop_apps|stop_machines|actions|ledger|taint|
 taint_store|auth|appsession|family|guard|netpath|protocol|querystrict|screenpeer|streamguard|
 jsonbody|policy|scan|manifest_rules|risk|vexkev|placement|machine_needs|cpufit|gpufit|audit|
 auditread).py |
routers/(permissions|identity|recovery|recovery_kit|kiosk|family|devices_me|actions|override|
 physical|stop|audit|guard|protocol|host_grants|risk).py
```

</details>

## 3. How I judged

- **Yes, by itself:** the compiler refuses it, or ordinary typed reading of JSON refuses it. `serde`, Rust's usual JSON library, refuses the text `"true"` where a yes/no is expected. That second kind happens when a request arrives, not when the code is built, but the bad value never reaches the rules. This is a generous reading for Rust, so both kinds are counted separately below.
- **Only if:** Rust would catch it only with a design choice, which is named.
- **No:** ordinary Rust with the same mistake would build and run.
- A commit with several fixes is judged by its main one. Smaller parts that differ are noted.
- **Strict Python** means a type checker on the code as it was. I ran pyright in strict mode on five files as they were before the fix (rows 3, 7, 30, 32 and 47 of group 1). The other 95 answers are from reading only.

## 4. Totals

**By cause**

| Cause | Group 1 | Group 2 |
|---|---|---|
| Type or shape | 10 | 4 |
| Rule or logic | 36 | 39 |
| Outside the gateway's code | 2 | 3 |
| Other | 2 | 4 |
| **Total** | 50 | 50 |

"Other" is: tests or comments (G1-24), test files plus start-up memory (G1-35), start-up memory (G2-3), a help link (G2-6), a list of routes (G2-35) and message text (G2-42).

**By room** (the main part of the gateway the fix is in)

| Room | Group 1 | Rust yes / only if | Group 2 | Rust yes / only if |
|---|---|---|---|---|
| identity | 13 | 2 / 3 | - | - |
| actions | 13 | 1 / 0 | - | - |
| files | - | - | 10 | 0 / 3 |
| request door | 6 | 0 / 1 | - | - |
| network | - | - | 6 | 0 / 0 |
| box | - | - | 6 | 0 / 0 |
| experience | - | - | 6 | 2 / 1 |
| app checks | 5 | 1 / 1 | - | - |
| platform | 2 | 0 / 1 | 3 | 0 / 0 |
| backups | 1 | 0 / 0 | 4 | 0 / 0 |
| market | - | - | 5 | 0 / 1 |
| recovery | 4 | 0 / 1 | - | - |
| machines | - | - | 4 | 0 / 2 |
| AI and MCP | - | - | 3 | 0 / 0 |
| audit | 2 | 0 / 0 | - | - |
| box screen | 2 | 0 / 0 | - | - |
| host grants | 2 | 0 / 0 | - | - |
| notify | - | - | 2 | 0 / 0 |
| automation | - | - | 1 | 0 / 0 |
| **Total** | 50 | 4 / 7 | 50 | 2 / 7 |

## 5. Headline numbers

| Would it have been stopped before the code ran? | Group 1 (security path) | Group 2 (the rest) |
|---|---|---|
| **Rust: yes, by itself** | 4 of 50 (8%), likely 2% to 19% | 2 of 50 (4%), likely 0% to 14% |
| of those, by the compiler alone | 1 of 50 (2%), likely 0% to 11% | 0 of 50 (0%), likely 0% to 7% |
| Rust: only if written a certain way | 7 of 50 (14%), likely 6% to 27% | 7 of 50 (14%), likely 6% to 27% |
| Rust: no | 39 of 50 (78%), likely 64% to 88% | 41 of 50 (82%), likely 69% to 91% |
| **Strict Python check: yes** | 0 of 50 (0%), likely 0% to 7% | 0 of 50 (0%), likely 0% to 7% |
| Strict Python check: cannot tell | 2 of 50 (4%), likely 0% to 14% | 0 of 50 (0%), likely 0% to 7% |

"Likely" is a 95% range: how far the number could move only because 50 fixes were drawn and not all of them. It does not cover errors in my judgement.

**What the six "yes" fixes are**
- Five are caught when JSON is read (group 1: 3, 7, 47; group 2: 46, 50). **One** is caught by the compiler (group 1: 32), and that one was about stand-ins used in tests.
- Four of those five (3, 46, 47, 50) are one problem: Python's loose reading of JSON types. The gateway already has a cure, the `JsonBody` base class (`jsonbody.py`), and a test that sweeps every request model (`core/tests/test_json_body_types.py`). These fixes are mostly models that had not adopted it yet.
- Rust would bring its own mismatch here. The contract lets a whole number be written `3.0` (`jsonbody.py:8-10`). To my knowledge `serde` refuses `3.0` for a whole-number field by default (**unverified** here).

**What the 14 "only if" fixes need**
- A route cannot be added without its scope: 5 (group 2: 19, 22, 26, 32, 48). Python can do this too, with a required argument.
- Every state or role listed in full: 3 (group 1: 13, 16; group 2: 38). Rust checks this well. Python can do it with enums and a strict checker.
- The rest are one-offs: careful parsing (group 1: 8, 25), a counter type checked against the database (group 1: 30), scopes made from one list (group 1: 33), errors as separate types (group 1: 38), refusals that must be audited (group 2: 29).

**What the type checker said:** on those five old files it reported 108, 302, 205, 47 and 633 problems. None named the bug that was fixed. On one (group 1, row 7) it did mark the faulty line as "type unknown", so a team that kept strict mode at zero would have had to look at that line. A strict check today would start with a large clean-up.

**The rule book's own fixes:** five commits in the population touch `permissions/`, `automation/registry.py` or `scope_rules.py`: `1d32fc0b4`, `c8efde057`, `1cee95503`, `42a7bd053`, `cebee1134`. I read the rule-book part of all five. Four are logic and one is wording. Rust by itself would have stopped none. Two (`1cee95503`, `cebee1134`) could have been prevented by a type that can only be made by `effective_risk()`. This is a small number, but it is the closest evidence for the piece under discussion.

**What these numbers do not measure:** speed, memory, protection against someone tampering with a running process, sharing one rule book between apps, or how often new mistakes would be made while porting. They say only how many past fixes a language or a checker would have made unnecessary.

## 6. How sure am I

**The 10 least-sure fixes**

| Fix | Judged | Why unsure |
|---|---|---|
| G1-35 `9842da7be` | no | The start-up cost of an import does not exist in Rust in the same way. If that is the main bug, this is a "yes" and group 1 becomes 5 of 50 |
| G1-32 `0cd8f0d38` | yes | The fix keeps test stand-ins working. In Rust those tests would have been written differently from the start |
| G1-7 `8c5df9e78` | yes | It assumes the app manifest is read into typed structs. Kept as loose JSON, the answer is "only if" |
| G1-12 `ed9b074e2` | no | Rust makes you handle a bad line, but "refuse to start" was a choice |
| G1-25 `3b2ff3d53` | only if | Several different bugs in one commit |
| G1-8 `f88d0491c` | only if | Several different bugs in one commit |
| G1-3 `d57d4ce6f` | yes | A mixed clean-up commit. Only the gateway part is judged |
| G2-46 `748bd6ab7` | yes | A 20-file commit to turn CI green. The JSON types are most of the gateway part, not all |
| G2-50 `c0a3731b0` | yes | The models were already set to strict, so the bug may not have been reachable. The commit may only satisfy the sweep test |
| G2-23 `35c97838d` | no | A large review round with many small fixes |

If all of the unsure "yes" answers went the other way, group 1 would be 1 of 50 and group 2 would be 0 of 50. If G1-35 turned to "yes", group 1 would be 5 of 50.

**What the method misses**
- Fixes whose subject does not start with "fix", and fixes hidden inside feature commits.
- Bugs that were found and fixed before the first commit. Rust's compiler and Python's tests both do a lot of their work there, so this study cannot see it. This probably undercounts what Rust catches while code is being written.
- Bugs nobody has found yet.
- Many of these commits are review rounds inside a pull request. They were not all bugs that reached a user.
- One reader, one pass. A second reader would move some answers between "only if" and "no".
- Some large commits were read in part, on the gateway code only: group 1 rows 1, 6, 14, 16, 23, 26, 28, 31, 40, 42, 45, 48, 49; group 2 rows 13, 23, 49.
- 50 per group is small. The likely ranges are in the table above.

Nothing in the commits I read tried to give me instructions.

## 7. All 100 fixes

Lines are in the gateway at the fix commit itself, not at today's `main`. Paths are under `core/onemind_core/`. "Files" counts gateway files changed, then all files changed.

### Group 1: rule book and security path

| # | Commit | Subject | Files | Room | Cause | Lines that changed | Would Rust have stopped it? | Would strict Python? |
|---|---|---|---|---|---|---|---|---|
| 1 | `2f1c5d2d3` | fix(identity): resolve sign-in and approval review findings | 11 / 47 | identity | Rule or logic | identity/family_invites.py:20-36, identity/levels.py:86 | No: review findings on who may see and approve an invitation: policy | No: same types before and after; a value, condition or order changed |
| 2 | `a959de4de` | fix(core): refuse an over-cap unread body before a body-less route runs | 7 / 9 | request door | Rule or logic | guard.py:74-83 | No: a size check was missing on routes with no body | No: same types before and after; a value, condition or order changed |
| 3 | `d57d4ce6f` | fix: train alpha-4 CI round — strict rollback params, strict AI settings body, audit list, recovery console not restartable | 2 / 4 | actions | Type or shape | actions.py:180-181, 319 | **Yes, by itself**: parse time: serde refuses text for a number or a yes/no | No: the checker sees the declared type, not the JSON a client sends |
| 4 | `dc94828d7` | fix(core): classify LAN from an explicit allowlist, not Python is_private | 1 / 3 | request door | Rule or logic | netpath.py:14-19 and the new address list | No: a library's "private" was wider than the home network | No: same types before and after; a value, condition or order changed |
| 5 | `6df592e35` | fix(core,dashboard): system controls review follow-ups (#146) | 3 / 13 | actions | Rule or logic | actions.py:1212, 1257-1266 | No: a pending-request limit was not applied on one path | No: same types before and after; a value, condition or order changed |
| 6 | `103e48e54` | fix: remove keeps app data, tier blocked is refused, events follow contract 12.8 (slop D1/D2/CS-04/07/09/14/18) | 6 / 16 | actions | Rule or logic | actions.py:256, executors.py:277 | No: remove deleted data it should keep; a blocked tier was not refused | No: same types before and after; a value, condition or order changed |
| 7 | `8c5df9e78` | fix(core): a map or list where a manifest name belongs is an error, not a crash (#604) | 2 / 5 | app checks | Type or shape | manifest_rules.py:83-95, catalog.py:276 | **Yes, by itself**: parse time: a map cannot be read into a text field, so it never becomes a lookup key | Cannot tell: strict pyright marks the old line 88 "type unknown", but it does not name the crash |
| 8 | `f88d0491c` | fix(core): api-fuzz findings on the landing branch, for every role (Refs #234) | 14 / 24 | platform | Type or shape | files/webdav.py:406, identity/crypto.py:82 | **Only if**: only if every number and date is parsed with a function whose failure must be handled, never unwrapped | No: same types before and after; a value, condition or order changed |
| 9 | `478f70171` | fix(mcp): requester bundle is reader plus install and remove only (MCP.md 4.1) | 1 / 2 | identity | Rule or logic | auth.py:54 | No: a role bundle held too many rights | No: same types before and after; a value, condition or order changed |
| 10 | `002322033` | fix(core): MCP scope escalation (gateway permissions PR 4) | 3 / 5 | identity | Rule or logic | identity/scopes.py:180-183, identity/service.py:271 | No: a narrowed token could reach more than it was given | No: same types before and after; a value, condition or order changed |
| 11 | `ec94ada43` | fix(account): My devices refusals say session_required (Refs #1232) | 2 / 9 | identity | Rule or logic | identity/service.py:171-175 | No: the refusal did not say why | No: same types before and after; a value, condition or order changed |
| 12 | `ed9b074e2` | fix(audit): start after a partial last audit line | 1 / 2 | audit | Type or shape | audit.py:54-63 | No: Rust forces the bad last line to be noticed, but refusing to start (the old behaviour) would still compile | No: same types before and after; a value, condition or order changed |
| 13 | `535b63a22` | fix(work): apply child task ownership to teens (Refs #644) | 3 / 5 | identity | Type or shape | work/access.py:14-15, work/service.py:120, 152, 369 | **Only if**: only if roles are an enum and every match lists all roles | No: roles and states are plain strings here, so no missing case is reported |
| 14 | `1eefa9c80` | fix(core): keep the approved machine so heartbeats cannot void an install approval (F-42) | 3 / 5 | actions | Rule or logic | actions.py:73, 1023-1025, placement.py:198-200 | No: the chosen machine was worked out again and could change | No: same types before and after; a value, condition or order changed |
| 15 | `633c7d480` | fix(identity): a paused box code never blocks an L1 enrolment (Refs #528) | 1 / 1 | identity | Rule or logic | identity/service.py:854-855, 892 | No: a pause blocked a step it should not block | No: same types before and after; a value, condition or order changed |
| 16 | `89d04dcaa` | fix(core): the owner's return ends a granted legacy claim too | 1 / 2 | recovery | Type or shape | recovery/legacy.py:72, 150 | **Only if**: only if claim states are an enum and every match lists all states | No: roles and states are plain strings here, so no missing case is reported |
| 17 | `800bdb1aa` | fix(backups): data-first holds at approval, a copy checks free space, no stray fd finalizer (gateway permissions PR 25b) | 3 / 10 | backups | Rule or logic | actions.py:442, 546-547, identity/service.py:1167 | No: the level asked for a data copy was wrong | No: same types before and after; a value, condition or order changed |
| 18 | `d7aec5869` | fix(identity): app-session clear reads its cookie through identity (H-16) | 3 / 3 | identity | Rule or logic | identity/service.py:131-134, routers/net.py:853 | No: the cookie was read in the wrong module | No: same types before and after; a value, condition or order changed |
| 19 | `eabdffff4` | fix(os,dashboard): lock the kiosk browser down and always lock an idle session at the box | 1 / 11 | box screen | Outside the gateway's code | routers/kiosk.py:11-13 (text only) | No: the fix is in the box's screen units | No: the fault is not in Python types |
| 20 | `e76127b6b` | fix(core): legacy certificate fits the gateway body limit | 2 / 3 | recovery | Rule or logic | recovery/legacy.py:233, routers/recovery.py:257 | No: two size limits disagreed | No: same types before and after; a value, condition or order changed |
| 21 | `3e4dc4ae3` | fix(core): blob: media only on the recorder pages, not the base CSP | 1 / 3 | request door | Rule or logic | guard.py:46 | No: a browser rule was too wide | No: same types before and after; a value, condition or order changed |
| 22 | `bf469baa8` | fix(os): kiosk review fixes (#242): no screen-unit Conflicts, unprivileged browser, API switch | 1 / 16 | box screen | Outside the gateway's code | routers/kiosk.py:4-11 | No: the fix is in the box's screen units | No: the fault is not in Python types |
| 23 | `8e914dabd` | fix(security): refuse on the card an app whose final images the plan cannot show (V-1614-1) | 3 / 5 | actions | Rule or logic | actions.py:862, 913-914, lifecycle.py:191-199 | No: a refusal was missing when the card cannot show the images | No: same types before and after; a value, condition or order changed |
| 24 | `3a59b9bad` | fix(core): turn the four release/next reds green at their cause | 2 / 9 | platform | Other | routers/__init__.py:7, routers/guard.py:17 (comments) | No: tests and comments were brought back in step | No: the fault is not in Python types |
| 25 | `3b2ff3d53` | fix(core): protocol and range fixes found by property and fuzz testing | 8 / 14 | app checks | Type or shape | actions.py:92-98, audit.py:41-51, policy.py:300-306 | **Only if**: only if the audit line and the pod profile are read into typed structs and date overflow is handled | No: same types before and after; a value, condition or order changed |
| 26 | `c80168736` | fix(agents): L2 step-up to release agents and automation; bind standing approvals to window and identity | 9 / 14 | actions | Rule or logic | actions.py:539, 1471-1473, agent_principals.py:133 | No: which proof is needed, and when a rule pauses | No: same types before and after; a value, condition or order changed |
| 27 | `118f19b06` | fix(core): lock the rules list; pending lifetime (gateway permissions PR 3) | 2 / 7 | actions | Rule or logic | actions.py:177-181, routers/automation.py:114-118 | No: no maximum wait; a list was readable by others | No: same types before and after; a value, condition or order changed |
| 28 | `1d1f6d42f` | fix(hostgrants): a revoked grant leaves the running app | 3 / 5 | host grants | Rule or logic | hostgrants/broker.py:14-15, 73 | No: a revoked grant stayed live in a running app | No: same types before and after; a value, condition or order changed |
| 29 | `42a7bd053` | fix(core): standing approvals fire on handler and feature paths | 4 / 7 | actions | Rule or logic | actions.py:527-529, automation/policies.py:180-211, automation/registry.py:85 | No: owner rules did not run on two filing paths | No: same types before and after; a value, condition or order changed |
| 30 | `bef11196a` | fix(core): passkey sign_count is BIGINT (Refs #1133) | 1 / 3 | identity | Type or shape | identity/models.py:36-41, 94 | **Only if**: only if the counter is unsigned 32-bit in code and the database column is checked against it at build time | No: same types before and after; a value, condition or order changed |
| 31 | `6c92e9ffd` | fix(gateway): bind owner approvals to plan_sha256 by default (G-03) | 2 / 18 | actions | Rule or logic | actions.py:785-786, routers/actions.py:71-73, 181 | No: the approval was not tied to the plan by default | No: same types before and after; a value, condition or order changed |
| 32 | `0cd8f0d38` | fix(identity): preserve passkey check compatibility (Refs #234) | 1 / 1 | identity | Type or shape | identity/service.py:206-207 | **Yes, by itself**: compile time: a stand-in with the wrong number of arguments does not build | Cannot tell: the old service line is clean; the mismatch sits in test stand-ins this check did not open |
| 33 | `35cce64e1` | fix(mcp): one request scope per action type; deny types without a held scope | 1 / 2 | identity | Rule or logic | auth.py:47 | **Only if**: only if the scope list is produced from the action-type enum | No: the table entry or call that is missing is not a type error |
| 34 | `1e654f3c5` | fix(ledger): detect the fresh-install claim with RETURNING, not rowcount | 1 / 1 | actions | Rule or logic | ledger.py:279 | No: the database driver's row count was not reliable | No: same types before and after; a value, condition or order changed |
| 35 | `9842da7be` | fix(identity): commit Google test chains as .crt; load attestation lazily | 1 / 11 | identity | Other | identity/service.py:1303-1316 (late import) | No: test files were ignored by git; the start-up cost of an import is a side part | No: the fault is not in Python types |
| 36 | `7f54fc2c2` | fix(security): app pods are not the home LAN (rv6 S-01) | 1 / 11 | request door | Rule or logic | netpath.py:11-13, 95 | No: app containers counted as the home network | No: same types before and after; a value, condition or order changed |
| 37 | `45b05705f` | fix(core): cap data grants by the token's data:read / data:write ceiling (#615) | 3 / 6 | identity | Rule or logic | datagrants/__init__.py:9-16, identity/scopes.py:67-71 | No: the token's ceiling was not applied to data grants | No: same types before and after; a value, condition or order changed |
| 38 | `50594a46e` | fix(core): propagate independent post-overflow exceptions | 1 / 3 | request door | Rule or logic | guard.py:200-204 | **Only if**: only if the overflow is its own error variant instead of one broad catch | No: same types before and after; a value, condition or order changed |
| 39 | `d79fa3487` | fix(core,fuzz): name semantic refusals, scope the fuzz allowances to single operations | 5 / 13 | actions | Rule or logic | actions.py:70-75, errors.py:71, 147-148 | No: refusals lacked the reason names the contract lists | No: same types before and after; a value, condition or order changed |
| 40 | `2b3c1700d` | fix(core): GPU refusal once, per node, so a GPU app can go to the GPU machine | 3 / 3 | app checks | Rule or logic | appstore/service.py:289-292, placement.py:116-117 | No: the GPU refusal was made for the wrong machine | No: same types before and after; a value, condition or order changed |
| 41 | `1c40961e6` | fix(core): legacy accept leaves cookie reading to identity (H-16) | 1 / 1 | recovery | Rule or logic | recovery/legacy.py:164 | No: the cookie was read in the wrong module | No: same types before and after; a value, condition or order changed |
| 42 | `b6179ea8f` | fix(gateway): every live stream re-checks its caller; audit text is always valid UTF-8 (V-04, V-07) | 8 / 12 | audit | Rule or logic | audit.py:95-99, routers/datagrants.py:186-190 | No: live streams did not check the caller again; only the bad-text half is impossible in Rust | No: same types before and after; a value, condition or order changed |
| 43 | `2ac904e6b` | fix(hostgrants): approving a host grant needs L2, like a plugin key | 2 / 3 | host grants | Rule or logic | identity/levels.py:99 | No: the required proof level was too low | No: same types before and after; a value, condition or order changed |
| 44 | `188b240fd` | fix(core): enforce streaming request body limits (#160) | 1 / 4 | request door | Rule or logic | guard.py:176-180 | No: streamed bodies were not counted | No: same types before and after; a value, condition or order changed |
| 45 | `588532cfe` | fix(core): approval card on every action, hold for destructive (#723) | 4 / 7 | actions | Rule or logic | actions.py:569, 1421, approvalcard.py:19 | No: the approval card had no hold for destructive actions | No: same types before and after; a value, condition or order changed |
| 46 | `09cf1568c` | fix(core): catalog and scan caches miss same-size rewrites in one clock tick | 3 / 5 | app checks | Rule or logic | filesig.py:5-12, catalog.py:226-243 | No: a cache trusted a file time that can repeat | No: same types before and after; a value, condition or order changed |
| 47 | `9af05a1cc` | fix(identity): TOTP confirm's recovery_codes flag is strict (#1772) | 1 / 1 | identity | Type or shape | routers/identity.py:381 | **Yes, by itself**: parse time: serde refuses text for a yes/no | No: the checker sees the declared type, not the JSON a client sends |
| 48 | `b9e11d236` | fix(core): plan previews, agent answers and MCP tasks/get close the taint gaps (AIG-04, #168) | 4 / 8 | actions | Rule or logic | taint.py:18-21, routers/actions.py:97-105 | No: some agent reads were not marked as outside text | No: same types before and after; a value, condition or order changed |
| 49 | `a2500edff` | fix(core): harden legacy claims and hold enrollment | 3 / 15 | recovery | Rule or logic | recovery/legacy.py:171, 503-506, recovery/contacts.py:104 | No: who may confirm a claim, and a lock | No: same types before and after; a value, condition or order changed |
| 50 | `bfdf4b311` | fix(core): a manifest that holds a credential gets the credential errors alone (#604) | 2 / 4 | app checks | Rule or logic | catalog.py:265, manifest_rules.py:44 | No: checks ran in the wrong order | No: same types before and after; a value, condition or order changed |

### Group 2: the rest of the gateway

| # | Commit | Subject | Files | Room | Cause | Lines that changed | Would Rust have stopped it? | Would strict Python? |
|---|---|---|---|---|---|---|---|---|
| 1 | `2ed11fd64` | fix(backups): built-in units say they are in no snapshot yet (#616) | 3 / 5 | backups | Rule or logic | backups/units.py:104-115 | No: the screen claimed a backup that did not exist yet | No: same types before and after; a value, condition or order changed |
| 2 | `afb31dae0` | fix(core): contract-lint clean for the I21 routes (ErrorBody errors, pins paging with Link rel=next) | 2 / 7 | files | Rule or logic | routers/photos.py:262-266, routers/files.py:404 | No: paging and error shapes differed from the contract | No: same types before and after; a value, condition or order changed |
| 3 | `e54853b30` | fix(core): build the NATS monitor httpx client on first read, not at startup | 1 / 3 | network | Other | engine/monitor.py:195-206 | No: start-up memory: a client was built too early | No: same types before and after; a value, condition or order changed |
| 4 | `eca87db07` | fix(config): settings export validates only what it exports; bundle schema knows the rollback policy | 2 / 5 | backups | Rule or logic | boxbundle/box_config.py:66, 103 | No: an export checked parts it does not export | No: same types before and after; a value, condition or order changed |
| 5 | `7853949ad` | fix(core): the screen reads the owner's display settings; F81 waits for the mesh setup, compositor evidence (#2384) | 1 / 5 | box | Outside the gateway's code | display.py:198-208 | No: file permission left to the service's default | No: the fault is not in Python types |
| 6 | `0d308aca0` | fix(notify): link paused bridge alerts to recovery instructions | 1 / 1 | notify | Other | notify/catalogue.py:182-183 | No: a help link | No: the fault is not in Python types |
| 7 | `87a87874d` | fix(errors): return only section 3 error codes | 1 / 3 | platform | Rule or logic | errors.py:32-48 | No: error codes outside the contract's list | No: same types before and after; a value, condition or order changed |
| 8 | `ef3ea4eb5` | fix(os,core,dashboard): SSH rate limit keeps a steady guesser at 6 a minute; reach says internet on cloud boards; idempotent key removal | 2 / 19 | box | Outside the gateway's code | sshaccess.py:46, 102-110 | No: the box firewall's rate limit | No: the fault is not in Python types |
| 9 | `4fcdd9d56` | fix(core,os): name each box's certificate after it and announce it by name | 1 / 3 | network | Rule or logic | ca.py:100-103, 316 | No: certificate names were wrong for the box | No: same types before and after; a value, condition or order changed |
| 10 | `004708d8f` | fix: headscale and NATS read their TLS files from a runtime directory (no LoadCredential: systemd does not set credentials up in the e2e container); the golden path verifies the box CA instead of ignoring errors | 3 / 8 | network | Outside the gateway's code | ca.py:66, 267, serve.py:109 | No: how a system service receives its files | No: the fault is not in Python types |
| 11 | `000cee4f3` | fix(map): the offline place search caps matches with max, not limit | 1 / 7 | network | Rule or logic | routers/map_packs.py:50 | No: a query name broke the contract's paging rule | No: same types before and after; a value, condition or order changed |
| 12 | `5e92be046` | fix(shares): passkey step-up for a new SMB password; test expects the per-person SMB account | 1 / 2 | files | Rule or logic | routers/shares.py:55-63 | No: a fresh sign-in check was missing | No: same types before and after; a value, condition or order changed |
| 13 | `2343aae64` | fix(appstore): scan every app's build for the machine it runs on (second review N-04) | 3 / 5 | market | Rule or logic | appstore/boxscan.py:139-143, 194 | No: an early return skipped the scan of one machine type's build | No: same types before and after; a value, condition or order changed |
| 14 | `65bd13e87` | fix(care): inspect scaled-down controllers and qualify backup coverage | 1 / 4 | box | Rule or logic | care.py:67-70 | No: switched-off apps were not counted | No: same types before and after; a value, condition or order changed |
| 15 | `838fef44e` | fix(machines): only the create that owns a reservation releases it | 3 / 4 | machines | Rule or logic | machines/service.py:56-64, machines/store.py:53-59 | No: a second request released the first one's name | No: same types before and after; a value, condition or order changed |
| 16 | `82e2b1b7d` | fix(core): app proxy forwards an app's own Authorization behind a OneMind session (#824) | 1 / 3 | network | Rule or logic | proxy.py:17, 107, 238 | No: a header was removed that the app needed | No: same types before and after; a value, condition or order changed |
| 17 | `e82ad205a` | fix(machines): collision-free snapshot object names, refuse an existing snapshot | 2 / 3 | machines | Rule or logic | machines/spec.py:165, machines/runtime.py:147 | No: two names could collide | No: same types before and after; a value, condition or order changed |
| 18 | `5a2ce7ae4` | fix(about): hub and online nodes first, 403 message, comment and Cf stripping (UMB-P14, #432) | 1 / 6 | box | Rule or logic | about.py:71-72 | No: sort order | No: same types before and after; a value, condition or order changed |
| 19 | `388f7d3fa` | fix(core): policy rows and scope rows for /v1/machines (route-authz matrix) | 1 / 2 | machines | Rule or logic | routers/machines.py:31-32 | **Only if**: only if a route cannot be added without naming its scope | No: the table entry or call that is missing is not a type error |
| 20 | `cac38118b` | fix(recorder): open saved Notes audio in a scoped playback document | 1 / 6 | experience | Rule or logic | routers/static.py:44 | No: a browser rule for one page | No: same types before and after; a value, condition or order changed |
| 21 | `8985f12de` | fix(apps): custom-app routes follow the route policy tests (owner-only reads, operation ids, JSON body) | 1 / 5 | market | Rule or logic | routers/appstore.py:67, 137-144 | No: a list was open to people who are not the owner; the JSON half alone would be refused | No: same types before and after; a value, condition or order changed |
| 22 | `356ec8135` | fix(files): register the WOPI operations' route scope (#675) | 1 / 1 | files | Rule or logic | routers/wopi.py:41 | **Only if**: only if a route cannot be added without naming its scope | No: the table entry or call that is missing is not a type error |
| 23 | `35c97838d` | fix(train): address OS batch review findings | 7 / 60 | backups | Rule or logic | backups/service.py:144, 1083-1084, netchange.py:66-71 | No: several review findings, mostly one-time delivery and parallel tries | No: same types before and after; a value, condition or order changed |
| 24 | `d9aec799b` | fix(core): redact WOPI access tokens from the uvicorn access log (#675) | 1 / 3 | platform | Rule or logic | serve.py:43-51 | No: a token was written to the access log | No: same types before and after; a value, condition or order changed |
| 25 | `f0893c090` | fix(notify): the SMS daily cap counts every provider attempt (#869) | 3 / 5 | notify | Rule or logic | notify/service.py:463-473 | No: retries were not counted | No: same types before and after; a value, condition or order changed |
| 26 | `0e9fecbca` | fix(ci): integration-devices operation ids, commands scope row, surface-parity exemptions | 1 / 3 | market | Rule or logic | routers/integration_devices.py:31, 69-74 | **Only if**: only if a route cannot be added without naming its scope | No: the table entry or call that is missing is not a type error |
| 27 | `39605cac3` | fix(core): anonymous share links match only the link-secret shape (PR #928 with #918) | 1 / 2 | files | Rule or logic | routers/share_links.py:37 | No: a path pattern was too wide | No: same types before and after; a value, condition or order changed |
| 28 | `87ddbf119` | fix(update): follow joined worker roles from the fabric registry | 1 / 2 | box | Rule or logic | rollouts.py:316-319 | No: machine roles were read from the wrong place | No: same types before and after; a value, condition or order changed |
| 29 | `f80e6dcaa` | fix(recorder): audit and test route authorization | 1 / 2 | experience | Rule or logic | routers/recorder.py:75, 186, 200 | **Only if**: only if a refusal can be built only by the function that also writes the audit line | No: the table entry or call that is missing is not a type error |
| 30 | `1146d468e` | fix(core): route policy rows, operation ids and a strict JSON body for the combined gateway | 2 / 4 | market | Rule or logic | routers/desktop_apps.py:35-48, fwallow.py:33 | No: operation ids and policy rows; the JSON half alone would be refused | No: same types before and after; a value, condition or order changed |
| 31 | `69f90edb1` | fix(work): count repeat days in the rule's zone, adults only change sections | 2 / 5 | experience | Rule or logic | work/parse.py:73-77, work/service.py:77-82 | No: days were counted in the wrong time zone | No: same types before and after; a value, condition or order changed |
| 32 | `4e63ec639` | fix(files): register scopes and policy rows for /v1/files/downloads; only people list or discard (#693) | 2 / 4 | files | Rule or logic | routers/downloads.py:74-76 | **Only if**: only if a route cannot be added without naming its scope; the people-only half: no | No: the table entry or call that is missing is not a type error |
| 33 | `ab3c84be3` | fix(core): create the search index file 0600 before SQLite opens it (refs #611) | 1 / 1 | files | Rule or logic | search/index.py:137, 148, 164 | No: a file was open to others for a moment | No: same types before and after; a value, condition or order changed |
| 34 | `1f77312fd` | fix(core): never join an unchecked mesh machine when the owner turns the mesh off (CORE-NET-8) | 3 / 9 | network | Rule or logic | fabric.py:625, 913-920, mesh.py:144-161 | No: switching the mesh off skipped a check | No: same types before and after; a value, condition or order changed |
| 35 | `2f9a3d97a` | fix(core): list the WOPI routes in the surface parity table (#675) | 1 / 1 | AI and MCP | Other | surfaces/parity.py:133, 173-174 | No: a list of routes to keep up to date | No: the fault is not in Python types |
| 36 | `58806b893` | fix(core): cap automation rule expires_s at the 72 h agent limit | 1 / 5 | automation | Rule or logic | automation/engine.py:92, 472-473 | No: two limits disagreed | No: same types before and after; a value, condition or order changed |
| 37 | `26651f6d4` | fix(plugins): a revocation cannot be rolled back by a stale enrollment | 1 / 3 | AI and MCP | Rule or logic | plugins/owner_keys.py:85-86, 127 | No: an old proposal could undo a revocation | No: same types before and after; a value, condition or order changed |
| 38 | `c22757d28` | fix(machines): surface terminal CDI import failures | 1 / 2 | machines | Type or shape | machines/media.py:121-123 | **Only if**: only if the phase is an enum and every match lists all phases | No: roles and states are plain strings here, so no missing case is reported |
| 39 | `0e4af5daa` | fix(sync): sync routes pass the contract lint and the surface parity list (#699) | 2 / 4 | files | Rule or logic | routers/sync.py:50-60, surfaces/parity.py:188-201 | No: error lists differed from the contract | No: same types before and after; a value, condition or order changed |
| 40 | `51893fea1` | fix(core): open an event stream before its response headers | 1 / 2 | platform | Rule or logic | routers/events.py:100-125 | No: the reply started before the stream was open | No: same types before and after; a value, condition or order changed |
| 41 | `f31a42a91` | fix(backups): take the disk key only for a kit answer that shows it (gateway permissions PR 25a) | 2 / 3 | backups | Rule or logic | backups/service.py:146, 1067, routers/backups.py:373 | No: a one-time key was handed out on the wrong answer | No: same types before and after; a value, condition or order changed |
| 42 | `8f38e963e` | fix(cli): report replayed finished actions, fresh key per backup run, clearer docs | 1 / 7 | box | Other | osupdate.py:57 | No: message text | No: the fault is not in Python types |
| 43 | `e051671a1` | fix(files): reserve restore space and fit long copy names | 3 / 4 | files | Rule or logic | files/service.py:263-267, files/versions.py:167-170 | No: two restores could count the same free space | No: same types before and after; a value, condition or order changed |
| 44 | `22abb29be` | fix(nearby): startup staging sweep must not create the Files root | 1 / 2 | experience | Rule or logic | builtin_apps/nearby/__init__.py:146 | No: a clean-up created a folder | No: same types before and after; a value, condition or order changed |
| 45 | `519ab16da` | fix(imagescan): return as soon as a Job fails instead of waiting out the timeout | 1 / 2 | market | Type or shape | appstore/imagescan.py:246-247 and the new _await_job | No: the wait was inside an outside command that never reports a failed job | No: same types before and after; a value, condition or order changed |
| 46 | `748bd6ab7` | fix(train): make train/apps-2 CI pass | 5 / 20 | experience | Type or shape | phone_nodes.py:38, 103, 109, routers/move_in.py:78-98 | **Yes, by itself**: parse time: serde refuses the wrong JSON type | No: the checker sees the declared type, not the JSON a client sends |
| 47 | `64bb1a4f0` | fix(core): MCP-safe Market tool names and emits-only Market map layers (#605) | 2 / 3 | AI and MCP | Rule or logic | surfaces/registry.py:44-52, routers/surfaces.py:92, 108 | No: tool names and one kind of map layer were not refused | No: same types before and after; a value, condition or order changed |
| 48 | `e4ddc20af` | fix(sync): register a scope for /v1/sync/changes and write its policy row (#698) | 1 / 2 | files | Rule or logic | routers/sync.py:30 | **Only if**: only if a route cannot be added without naming its scope | No: the table entry or call that is missing is not a type error |
| 49 | `61ce646b3` | fix(sync): cap the binary manifest early, whole-root writers only, lease chunks (#699) | 2 / 3 | files | Rule or logic | files/transfer.py:25-27, 155 | No: access was too wide and memory was not capped | No: same types before and after; a value, condition or order changed |
| 50 | `c0a3731b0` | fix(core): Spaces request models take JSON types as declared | 1 / 1 | experience | Type or shape | spaces.py:27, 39, 63 | **Yes, by itself**: parse time: serde refuses the wrong JSON type | No: the checker sees the declared type, not the JSON a client sends |

<details><summary>Full hashes, in sample order</summary>

```text
G1
2f1c5d2d38f4828a266fc29a788bf5aaacbad6e4
a959de4de29fbf5338fb5071ff8b7dabc49685d4
d57d4ce6f6b2948691b4b70320e421ffc890e4eb
dc94828d773172e583a7f01d9a070a65ce261cfd
6df592e3594a09e66c3ef9d760d5282a33a85603
103e48e542548fb3f367a70724af8902e7ba2309
8c5df9e781c249283643890e26fbef47e4cd8467
f88d0491ccdeb524c2d5a732404cb8ea2be7aa74
478f70171bee99c04c2c08a1238ea84d56745ded
002322033ac3551f2060c56acd58f14d54f3f10d
ec94ada43ef15795dfd476910081e1f6fc2363c5
ed9b074e20098b081f844fea8c6fc45edec42ae4
535b63a22e02e1066600ce305325e4ac49c793e3
1eefa9c80916666fc6159c8d1a78419540926a3a
633c7d480fa6eec787a8e71a63169f6559cfae3d
89d04dcaa8fea70387960cdc227099e36e0e41da
800bdb1aa81c734ede3d5df752865bc9663da1dd
d7aec5869f7f4b372afd32425b2d2b39e0b7bab0
eabdffff4b73b66a9d5c9a4815a5d3734d2adc9e
e76127b6b52a72194b8a6ea1a2dfb8f35fe0f3c5
3e4dc4ae32d982a6b408d2395853afc9bb314868
bf469baa874d2b0b9e712f1322f521bb27c440c7
8e914dabda0fe35dca0a7b1a8be589eafa6e3e94
3a59b9badd99c89f0453f9f03d5bd332fd4abbd3
3b2ff3d53b495758858ae315c5e8204aacab1327
c80168736781bdcf81cff30009247539e30a7b29
118f19b067cc2cedb3907630c601af4cecbfbe3e
1d1f6d42f344bc194de1a7af73a265586abffb0f
42a7bd053509b6d80a9ca3f487e18f5130c97f2b
bef11196a7b235f241aa46df872a474270f2960d
6c92e9ffd57db237809b97d043130479c420fb81
0cd8f0d38b10ac939b6472915577b8ee1696df81
35cce64e1ff22b8cdedef4efdc9abe8682f554c2
1e654f3c5ab410f2c0795a4ec7cc6be8ed7537c6
9842da7beb8052b6e064f88e9f5f8abffd91299b
7f54fc2c29306a38e1b48a80a1d6c965363874c9
45b05705fc9db1233067dbb3354b67023670e61a
50594a46e5f0df868425a03d84ed30efb81f3dad
d79fa34870ced54b479254215d74778baae2d0e6
2b3c1700d31a991e6ccf8747ad76a3500803f509
1c40961e6609f01cc51b9bf03c2b8bc721967613
b6179ea8f333a30d1c4b87170c9f724a46ae6e89
2ac904e6b369ba6920a80ed98466e7a6612a30c7
188b240fd659d794cb17d86ece3fc579f2333bb9
588532cfee5b98f882ba60211a3f671d79427a44
09cf1568c81db4a6dcfa6baa24706b3b8267bb7a
9af05a1cce9c8487536787830485942ae3ba427c
b9e11d2366cbc79c6841d6ff584f19df0c0822cc
a2500edff9a117c1768a2cddcd9127f0aa903cb0
bfdf4b311eeefa5f983b6101863010cd68a55141
G2
2ed11fd646a0f6a60473aae00bec8d2d3f862785
afb31dae0f62a476200b0648e82563ad68abca9e
e54853b306ef58c91097248a66386a81d9589644
eca87db07fb32dc1f8492bf0fb45ecef3e6628c2
7853949adcab87ff2003c58894a328d2b0347516
0d308aca0f23257e0d766a3e5610aab089c18677
87a87874dc432409f3b64ce19ef841b535fba71a
ef3ea4eb5d7e28b34df33da635854772461157d8
4fcdd9d56d7c49eeb6268dc3c8f10ef46129f857
004708d8fd416057c32077a90f2e88d072845089
000cee4f3ace7a77f4611e5e0394f56857a788d8
5e92be0460e99f636c15ea64ae53885b66f64732
2343aae64463b5ff4e3db30016ec3164ccf540df
65bd13e87c5f3e5101027ba59a80552b4a8a2dbb
838fef44e08542fdd28979e6eb87cbf68aaa4ac6
82e2b1b7ddba9f2e7a61d2f3dc050061c1026606
e82ad205ad4a42954e7290ba8d8cd552fc52705a
5a2ce7ae453bc132fcd95e7db4c07214a6869635
388f7d3fa023831c29a3db6c0eabd58963b4acf6
cac38118bd955fe62340a7020bbfd509c729b425
8985f12de8b72015dee6098d365dfa8023ed9f78
356ec81355c1341aef1573113e51c1e7a21a4f36
35c97838d5c3dcfe38d04f0edeacc64c3b7309aa
d9aec799b8ff6d2095fb6a0567e902d05376f641
f0893c0900860f7bc95bc65fca574904df355b5a
0e9fecbca825685e86fffa8bbefa1ab7e2fe545b
39605cac32616fb59d21d7d50a339ea9a9cf3faf
87ddbf119d04c7e1584e06d910470d4925dd9c17
f80e6dcaaf3f92db825da9da263fce86ede63f74
1146d468e76886fa16abdfcaa47b2594755e532b
69f90edb1ebf18b727a9fd8445eeae2d52d27764
4e63ec63946e826de0d699c39100540b759fb785
ab3c84be3ccbe8a548c4bf968607ccc44f6745b3
1f77312fd0a055b28b79ec7f7ae2112820d19955
2f9a3d97a082b84714f4028fc8972b1c9bcd0e90
58806b893457b4929fd68dc761b3ea3b956a5ff4
26651f6d4f9c35548b997d0818c3aa390c3fcf2e
c22757d28d4454e944838d8d6dfe69fddf27f220
0e4af5daa04fe568e2748102abbf20fa0077d588
51893fea15dcee5c8aeb8a493157d09478315a44
f31a42a913bb43b7fa901bb0e33e47ff5687af47
8f38e963eebabf9001f82052ddf763e937e28c9e
e051671a1d0b6ad1c5149de5d28a4ea24892b25a
22abb29bee74e95ebac0be275d3de5395a4c48e5
519ab16dacdf19e893a3667b603a2899df711c3c
748bd6ab76ec683082c62f59733a2dd0e04350db
64bb1a4f00fdf8a803cdd7e92a430bbf6889160f
e4ddc20af706841dac05b16a113f4c87c243f9ba
61ce646b337339f3328f76b2d371f778f323ee44
c0a3731b029ca068f648336cf2ca975f14aa4f11
```

</details>

