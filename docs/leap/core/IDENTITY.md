<!-- SPDX-License-Identifier: Apache-2.0 -->
# Household identity (CORE-SEC-2, CORE-SEC-3, DEV-API-5 part)

**Date:** 2026-11-12 · Part of [the leap](../README.md) · **Branch:** `feat/identity` · **Contract:** [§12.6](../../../sdk/contracts/poc-v0.md) (identity), §12.3 (step-up), §12.4 (`approve-options`) · **Backlog:** H-09 (tokens), H-16 (CSRF), H-21 (role reads) in [`HARDENING-BACKLOG.md`](../../security/HARDENING-BACKLOG.md) · **Code:** `core/onemind_core/identity/`, `core/onemind_core/routers/identity.py`, tests `core/tests/test_identity.py`.

> **Explain it like I am the founder**
> Until now the box knew people only by long passwords written into a file ("static tokens"). Anyone holding one was that person, forever.
> Now the box has **accounts**: you (the owner), adults, guests and children. You create the first owner account with the token the installer printed. Then you invite the others with a one-time link.
> People sign in with a password, plus an authenticator app if they want, or with a **passkey**. A passkey is a key pair kept by the phone or laptop and unlocked by your fingerprint or face. The box stores only the public half, so there is nothing on the box to steal.
> The rule that matters most: **once you have a passkey, every approval needs a fresh passkey signature over that exact action.** A stolen browser cookie, or a stolen token, can no longer approve anything.
> Scripts and agents get **API tokens** that say exactly what they may do, expire, and can be revoked at once.
> Guests and children see only the apps you share with them.

## 1. What a request carries

| Credential | Who uses it | How the box checks it |
|---|---|---|
| Cookie `onemind_session` (`__Host-` prefixed when `Secure`) + header `OneMind-CSRF` | the dashboard and phone web view | session row by sha256; idle 72 h, absolute 30 days; the CSRF header is required on every non-GET (H-16) |
| `Bearer om_ses_…` (1 h) + refresh `om_ref_…` (30 days, rotates on use) | the CLI and apps signing in as a person | session row by sha256 |
| `Bearer om_pat_…` / `om_agt_…` | scripts, personal agents | token row by sha256 (or the previous hash inside a rotation grace period) |
| `Bearer <static token>` | headless setups, the install owner token | `ONEMIND_TOKENS_FILE`, unchanged from contract v0 |

Static tokens are looked up first, then §11.2 app agent tokens, then identity. Only `identity/service.py` reads cookies; a test enforces that (H-16).

## 2. Sign-in flows

```console
# First owner, on a new box, with the token install.sh printed:
$ curl -X POST https://box.local:8443/v1/auth/setup -H "Authorization: Bearer $INSTALL_TOKEN" \
    -d '{"username":"zeus","password":"…","client":"cli"}'
→ 201 {"access_token":"om_ses_…","refresh_token":"om_ref_…","session":{…},"principal":{…}}
```

- **Setup** (`POST /v1/auth/setup`) works only while the box has no accounts. It accepts the install owner token or the contents of `ONEMIND_IDENTITY_SETUP_TOKEN_FILE`.
- **Invite** (`POST /v1/users {display_name, role}`, owner) returns `one_time.enrolment_url`, valid 24 hours and single use. The person opens it, picks a username and password (`POST /v1/auth/enrol`), and can then add a passkey.
- **Password** (`POST /v1/auth/login {username, password, totp?}`). With an authenticator app set up (`/v1/auth/totp/setup` then `/confirm`), the 6-digit code is required; a code is never accepted twice.
- **Passkey** (`POST /v1/auth/login/options` then `POST /v1/auth/login {passkey}`).
- `"client": "browser"` (default) sets the cookie pair; `"cli"` or `"app"` returns bearer tokens.
- 10 failed attempts a minute from one address lock that address out for 15 minutes (`429 rate_limited`, `Retry-After`). A session that is valid but not from this place (`401`, reason `remote_factor_required` on a request that carries a session) and one refused because the box's screen is locked (`401`, reason `screen_locked`) are not failed attempts; a wrong password at the lock is. The hub's own reads for the briefing keep the place of the request they are made for.
- **`/signin`** is the address the box and the CLI hand out. It leads to the dashboard's sign-in page and takes an invite code along: a browser keeps the part after `#` and never sends it to the box. A box without a dashboard shows a small page of its own there, for setup, enrolment, sign-in and adding a passkey.
- **The page** (`dashboard/src/pages/SignIn.tsx`) asks for a name and a password. The code from the phone is a second step, and only the hub opens it: `totp_required` or `totp_invalid`, after the password was right. `remote_factor_required` (away from home, no authenticator on the account) opens a step without a field, because no code can help there. The page forgets the password when the person leaves the step. Everything else is under "Need help?".

### A sign-in that lasts

> **Explain it like I am the founder**
> When you sign in, the box gives your browser a key it keeps in a pocket that no web page can look into. The browser shows the key by itself on every visit, also in a new tab. So you sign in once, and it holds while you use it.
> Walk away, and the page locks after your lock time. Close the browser and come back later than that, and it asks for your password first.

- **Opening the page:** the dashboard asks the hub who is signed in (`GET /v1/me`) and shows nothing of a person before the answer. No person's token is stored in the browser. An access token under "Need help?" is still for that one tab.
- **On every change** the page repeats the CSRF value in `OneMind-CSRF`. One wrapper does it for every request (`dashboard/src/lib/browserSession.ts`).
- **The last use** is kept in the browser: a key, a click or a moving pointer on the page, in any tab. An app's own traffic never counts. When it is older than the person's lock time (15 minutes for an owner), missing, or in the future, a page that opens locks before it shows anything. A page that stays open measures the time since the last touch with two clocks, the computer's and one of its own that nobody can set, and locks when either says it is over: setting the computer's clock back wins no time. A last use from the future does not count. A person without a lock time (never set, as for everyone who is not an owner, or switched off) gets 15 minutes here too, so nobody stays signed in for days after closing the browser. Their setting does not change, and a page that stays open still never locks by itself.
- **The page's lock** closes the page at once in every tab and then tells the hub, again and again until the hub has heard, also after a reload. The page opens only with a new sign-in. Another tab that only notes that the hub has heard does not disturb a sign-in on its way; a new lock or a sign-out does.
- **The lock of the box's screen** (`screen_locked`) is not a sign-out: the page hides everything, waits, and comes back by itself after the unlock, with the open work as it was. The map's live feed rests meanwhile and is opened once more after the unlock. The hub gives the same answer when a sign-in at the box's own screen got no request for the screen's lock time (10 minutes unless the owner changed it), for example after its tab was closed. Then the screen itself is not locked and nobody is asked for an unlock. So the waiting page always has a button **Sign in again**: it ends that sign-in at the hub, closes the work that was open behind it, and goes to the sign-in page.
- **Signing out** ends the session at the hub and closes the page in every tab. If the hub does not answer, the page stays signed out and tells it later. Pressing **Sign out**, also on the lock screen, clears text in Notes that was not saved, in every tab it signs out and without a question. A lock, a sign-in that ran out and **Sign in again** keep that text for the same person; nobody else sees it.
- **Installed apps:** while the page is open and not locked, it renews the pass after 45 minutes.
- **Signing in again after the page's lock** starts a new sign-in and ends the old, locked one. What an app still had open under the old one stops within about a second: a running download or upload, a playing film. The page asks for a new pass at once, so the app opens again without a sign-in; the transfer or the film has to be started again.

### Installed apps, and a page that locks itself

> **Explain it like I am the founder**
> An installed app lives at its own address, so it cannot see how you signed in. Before an app opens, the page asks the box for a **pass** for it. The pass is sealed: only this box can read it, it works for apps only, and it lasts one hour.
> When you signed in with a browser, the pass holds nothing but the number of your sign-in. Every time it is used, the box looks up that number and asks again: is this person still signed in? Sign out, and the apps close with it.
> A page can also **lock itself**, for when you walk away. The box then refuses that sign-in everywhere until you sign in again.

- **The pass** (`POST /v1/auth/app-session`): a token sign-in is sealed as its token, a browser sign-in as its session id, never as its cookie, the cookie's hash or its CSRF value. A session id that did not come out of a sealed pass signs nobody in. A browser sends `OneMind-CSRF`, as on every change.
- **Asked again at every use** by one function, `IdentityService.app_session`: not signed out or revoked, inside the 72 hours and the 30 days, account active, credentials unchanged, setup finished, the home-network rule for the way the app request came, and the lock of the box's screen. The sign-in, the per-app sharing check and connections that are already open all use it. An open WebSocket, a running answer (one with nothing to say too) and an upload close within about a second. A credential that ends in the middle of a request leaves that request watched, never unwatched.
- **App traffic is not use.** It never moves `last_seen_at`, or an app that asks every few seconds would keep a forgotten sign-in alive for 30 days.
- **The lock** (`POST /v1/auth/session/lock`, browser sessions only): every route but signing out and the locks answers `401`, reason `session_locked`. The box screen's own lock says `screen_locked`. There is no unlock route: signing in again opens the page, with the ordinary rate limit and audit, and when it is the same person in the same browser the hub ends the locked session. Apps opened before the lock go on until their hour is over; on the box's own screen they close with the page.
- Without TLS (development) the app cookie is called `onemind_app_session`, because there the browser's own cookie is already `onemind_session`.

## 3. Approvals with a passkey (F-2)

```http
POST /v1/actions/7f3c/approve-options          (owner)
→ {"challenge": "…", "action_sha256": "sha256:…", "plan_sha256": null, "expires_at": "…", "publicKey": {…}}

POST /v1/actions/7f3c/approve
{"webauthn": {"id": "…", "clientDataJSON": "…", "authenticatorData": "…", "signature": "…"}}
```

- The challenge is `sha256(action_id ‖ action_sha256 ‖ plan_sha256 ‖ nonce)`, valid 120 s, single use. `action_sha256` covers the action's id, type, params, requester and expiry; if any of them changes, the approval fails with `409 stale_precondition`.
- Once any active owner has a passkey and `ONEMIND_IDENTITY_REQUIRE_PASSKEY_APPROVAL` is on (the default), an approval without an assertion gets `401 unauthenticated`, reason `step_up_required`. A signed-in owner must use their own passkey. A static owner token may approve only with an owner's assertion.
- Before any owner has a passkey, approvals work as in v0. When the approver signed in through identity, the audit records `auth.approval.token` (F-12).
- Creating or changing users, sharing an app more widely, and adding or removing a passkey need a passkey sign-in in the last 5 minutes (`step_up_s`). Disabling a user, revoking a session or a token, and narrowing sharing need no step-up: removing power is always immediate (§12.1).

## 4. Roles, scopes and tokens

- Role defaults (§12.6) apply to identity sessions when `ONEMIND_IDENTITY_ENFORCE_ROLE_SCOPES` is on (default): owner `*`; adult every `:read` except `users:read`, plus `actions:request`, `tokens:self`, `logs:read`, `notifications:write`; guest and child the short lists of §12.6.
- Each route maps to the scopes that grant it in `identity/scopes.py`. A feature adds its own routes with `register_route_scope(methods, path_regex, scopes)` in its `register()`. A `/v1` route with no entry needs `*`, so it fails closed for scoped tokens and non-owners.
- A narrowed scope (`actions:read:own`, `actions:request:app.install`) does not satisfy a route that asks for the broad scope. It takes effect once the owning module filters by owner or type (DEV-API-7, DEV-MCP-2).
- `POST /v1/tokens {name, principal: "self" | {kind: "agent", id: "agent:<name>"}, scopes?, expires_in_days?}` → `201` with `one_time.token`. Person tokens: up to 365 days (default 90), default scopes = the creator's. Agent tokens (F-15): the `reader` bundle, 90 days at most. Nobody can grant a scope they do not hold. `actions:approve`, `*:admin`, `users:*` and `tokens:*` are never minted for an agent (`403`).
- An agent or person token is checked against its owner's **current** role on every request; disabling the person kills their tokens.
- `POST /v1/tokens/{id}/rotate {grace_s ≤ 3600}`, `DELETE /v1/tokens/{id}`. `GET /v1/tokens` lists file tokens read-only (`source: file`) to the owner.
- Guard rails (review of 2026-11-12):
  - Only the person who holds a token may rotate it, because rotating returns a working secret. An owner may still revoke anyone's token (`403` on rotate).
  - A token minting a token cannot give the new one a later expiry than its own.
  - A personal agent id cannot reuse an app's agent principal (`agent:<app-id>`), a static-file principal id or another person's agent id (`409`, `agent_id_taken`). Otherwise its requests would show up as that principal's.
  - Changing your own sign-in credentials needs a signed-in session, not an API token (`403`, `session_required`). This covers adding or removing a passkey, the password and TOTP. With a narrowed owner token you see and revoke only your own sessions; you need a full owner session or token to revoke anyone else's.
  - An approval with a passkey is refused (`409 plan_changed`) when the action's `plan_sha256`, or the one in the body, differs from the hash the challenge was issued for.
  - `POST /v1/auth/login/options` returns `429` once 1,000 unused sign-in challenges are open.

## 5. Per-app sharing

`GET`/`PUT /v1/apps/{id}/access {roles, people, auth}`. With no record, an app is shared with `owner` and `adult`. `owner` is always added. `GET /v1/apps` hides unshared apps from guest and child sessions on the next request. The networking stream's forward-auth calls `IdentityService.can_open(principal, app_id)` (on `app.state.identity`).

## 6. Settings (`ONEMIND_IDENTITY_*`)

| Variable | Default | Meaning |
|---|---|---|
| `RP_ID`, `ORIGINS` | request host; `https://<host>` | WebAuthn relying party and allowed origins (http only for localhost) |
| `COOKIE_SECURE` | `1` | turn off only on a plain-HTTP dev box |
| `REQUIRE_PASSKEY_APPROVAL` | `1` | §12.3 / F-2 |
| `ENFORCE_ROLE_SCOPES` | `1` | §12.6 / F-14 role defaults for identity sessions |
| `SESSION_IDLE_HOURS`, `SESSION_MAX_DAYS`, `ACCESS_TOKEN_MINUTES`, `REFRESH_DAYS`, `STEP_UP_S` | 72, 30, 60, 30, 300 | lifetimes |
| `LOGIN_FAILURES_PER_MIN`, `LOCKOUT_MINUTES` | 10, 15 | back-off (§12.1) |
| `SETUP_TOKEN_FILE` | unset | optional first-boot token for `POST /v1/auth/setup` |

## 7. Choices and limits (see DECISIONS-NEEDED §1.2)

- Passwords: stdlib scrypt, N=2^15, r=8, p=1, parameters stored per hash. TOTP: RFC 6238 SHA-1, 6 digits, ±1 step, replay-protected. TOTP secrets are stored readable (protected by the data-disk encryption of H-11).
- WebAuthn: `webauthn` 3.0.1 (BSD-3-Clause), with user verification required and attestation `none`.
- Static-file tokens keep v0 behaviour: no role scopes and no sharing filter.
- Audit lines (through `publish_event`): `auth.setup.*`, `auth.login.{succeeded,failed}`, `auth.enrol.*`, `auth.session.{revoked,refreshed,locked}`, `auth.logout`, `auth.passkey.*`, `auth.totp.*`, `auth.password.*`, `auth.token.{created,rotated,revoked}`, `auth.step_up.{succeeded,failed,required}`, `auth.approval.token`, `authz.denied`, `user.{created,updated,disabled}`, `app.access.updated`. No line carries a password, token, cookie or code. Successful token use is recorded as `last_used_at` (at most once a minute), not as an audit line per request.

**Not in this branch (follow-ups):** `onemind tokens` CLI (DEV-CLI-9); break-glass rotation of the static owner token after first use; the `approval` field and `approved_via` on the action (DEV-API-7); adults requesting actions (the §3 action rules still allow only owners and agents); the `:own`/`:<type>` narrowing filters; `POST /v1/agents/{id}/suspend` (CORE-SEC-6); Kanidm/OIDC (CORE-SEC-10); dashboard screens (UI stream).

## 8. The box's own sign-in screen (WO-72)

> **Explain it like I am the founder**
> The screen in your room shows who can open it: a tile with a name for each person. Pick yourself, type your password.
> The names go to that screen only. Anyone else who asks, on your home network or on a web page open on the box itself, is told that there is no such thing.
> Trying the other names does not give anybody more tries. There is one count for the whole screen.

- **The tiles** (`GET /v1/auth/screen/people`): an id and a name for each person who could open the screen now, the one who used it last first. That is every active owner with a password, and anyone else with a password and a live session on this screen. The hub answers only a connection over loopback that the kernel says the screen's own account (`onemind-kiosk`) opened (`screenpeer.py`), and never one a browser marked as coming from a page. Everyone else gets the `404` of an address that does not exist. The account is the boundary: any program that runs as that account can read the names.
- **Opening it** (`POST /v1/auth/screen/unlock`, at the box only): `password` with `person_id` (a tile) or `username` (a typed name). Then only that person's password is checked. With neither, the password is tried for everyone who may open the screen, which the fallback lock (swaylock) needs.
- **What the screen can say**, from the status and the `reason`:

| Answer | Means |
|---|---|
| `200` | open |
| `401` `bad_credentials` | the name and the password do not match; the same for a name nobody has |
| `403` `owner_only` | the password is right, but this person may not open the screen now |
| `429` `too_many_failures` | this screen's own limit: ten wrong tries in a minute, then 15 minutes |
| `429` `auth_backoff` | the limit of the whole address: more than ten refused requests in a minute from any program on the box, then 15 minutes. The tiles get it too |
| `429` `rate` | too many requests at once. Not about passwords; over in a second |

- **A `429` never says anything about the password:** it was not checked. `Retry-After` (and `retry_after_s` in the body) is the real time left in seconds, rounded up.
- Every wrong try is in the audit log (`auth.screen.unlock_failed`) with the person's id when one was named. A typed name that is nobody's is not written down, because people type their password into the wrong field.

### The program on the screen

`onemind_sign_in.py` (desktop only; the kiosk has no session lock and keeps what it had). It draws on the compositor's session lock (`ext-session-lock-v1`) through Debian's own binding, `gir1.2-gtksessionlock-0.1`, and is a window of the lock-keeper in `onemind_display.py`, as swaylock is.

- **Only two things open it:** the hub's `200` to a password typed there, and `SIGUSR1` from `onemind-display`, which it sends on the hub's word that nobody has a password yet. The program ends with `10` then; any other end counts as "it died" and opens nothing.
- **It fails closed.** It cannot lock: swaylock shows at once. It dies while the screen is locked: the compositor keeps the screen shut and the keeper starts it again; after three quick deaths swaylock takes over. swaylock cannot lock either: the session ends on greetd's safe screen, also for a lock after idle time or one an owner asked for from elsewhere.
- **The password** goes from the field into one request to loopback, is never sent twice, and is wiped after 30 seconds without a key.
- Proof on a booted machine: F81 to F86, F90 and F92 to F95 in `test/qemu/CRITERIA-FIRSTBOOT.md` (section 72).
