# Settings, accounts, security and approvals: daily-use audit

Scope: the owner's control centre (Settings pages, sign-in and keys, approvals, standing approvals, Stop, permissions, privacy, audit). Code read at the `research-debian-deep` checkout. Not legal advice (licences below are from Debian's copyright files).

## The answer

**Almost daily-use ready. Score 7.5 / 10.**

The hard part is built and real: sign-in with passkeys, password and authenticator code, a tamper-evident audit log, an approval queue with biometric approval on phone and Mac, standing approvals, deny rules, permission modes, and a working Stop. Every page I traced calls a real gateway route; I found no fake-data page (demo mode shows "Connect to a real hub", e.g. `SignInKeys.tsx:61`, `StandingApprovals.tsx:67`).

What keeps it from 9: (1) things the box can already do but the screen blocks (timed Stop), (2) day-to-day awareness features people expect from a security centre (new sign-in alerts, audit search and export), (3) the box's own screen and Linux/Windows desktops have no fingerprint or key sign-in (`biometric.rs:10`, `approvals.rs:16`), and (4) some tiny items (all other sessions, token limits).

Terms. **Approval**: the box asks the owner before something risky happens. **Standing approval**: "yes, always, within limits". **Passkey**: a sign-in key stored on a phone or YubiKey instead of a password. **PAM**: Debian's plug-in system for logins on the box itself. **Audit chain**: a log where each line carries a hash of the one before, so edits show.

## Works today

| Feature | Status | Trace (screen, route, effect) |
|---|---|---|
| Settings hub, search, per-section pages | Works | `pages/Settings.tsx:18-75` lazy-loads pages from `screens/settings-pages/*.ts` (29 sections; 8 redirect to own screens, e.g. `backups.ts`); Pro-only sections hidden for simple view (`Settings.tsx:33,66`) |
| Security overview (live rows) | Works | `SettingsSecurity.tsx:48-95` reads passkeys, sessions, tokens, agents, kill switch, audit verify, TLS, disk encryption from `/v1/...`; shows "failed" per row instead of guessing |
| Passkeys: add, list, remove (step-up) | Works | `SignInKeys.tsx:69,89-110` -> `routers/identity.py:702-716`; delete needs a fresh key grant `identity.py:722` |
| Trusted key models (L2), phone approval keys | Works | `SignInKeys.tsx:248,320`; `identity.py:741-769`; levels L1/L2/L3 defined in `identity/levels.py:2-12` |
| Password, authenticator code (TOTP), recovery codes | Works | `AccountSignIn.tsx:89-153` -> `identity.py:774-810`; CLI `account_security.go:97-228` |
| Sessions list and revoke one | Works | `Account.tsx:66,140` -> `identity.py:693-697` |
| Login throttling | Works | `identity/service.py:158-199` (failures per minute, lockout, 429) |
| Recovery: kit, trusted contacts, legacy contacts, 72 h remote wait | Works | `RecoveryContacts.tsx:71-321` -> `routers/recovery.py:345-547`; `SignInKeys.tsx:173-216` |
| Approval queue (approve, deny, step-up) | Works | `Approvals.tsx:239` calls `GET /v1/actions`, `approve-options`, `approve`, `deny`; `routers/actions.py:178-305` |
| Phone approvals with biometrics and push buttons | Works | `ApprovalsScreen.tsx:315-449`, `pushPings.test.ts:24-30`, `mobile/src/approvalKey/` |
| Mac Touch ID before approve | Works (macOS only) | `biometric.rs:110-124`, `approvals.rs` tray |
| Standing approvals (list, confirm, narrow, revoke, revoke-all) | Works | `StandingApprovals.tsx:84-111` -> `routers/automation.py:221-281`; CLI `permissions.go:125-250` |
| Deny rules, permission modes | Works | `permissions/Rules.tsx`, `Modes.tsx`; `routers/permissions.py:216-275`; CLI `permissions.go:37-361` |
| Data and hardware grants (list, revoke) | Works | `AccessGrants.tsx:99,141` -> `routers/datagrants.py:243`, `host_grants.py:73-84` |
| Audit timeline with chain check | Partly | `Activity.tsx:28-33` shows the last 200 records, actor filter and text search in the UI (`AuditTimeline.tsx:59`); API supports many filters (`routers/audit.py:51-72`) the screen does not use; no export; CLI has only `verify` and `tail` (`cmd/onemind/cli/audit.go:23-29`) |
| Stop (agents, apps, machines, sessions, network) | Partly | Backend solid: `/v1/stop` apply and resume, durations `15m/1h/until_resumed` (`routers/stop.py:43`, `stop.py:301-303`). Screen allows only "until resume" (`Stop.tsx:114`); place and "started by Legacy" filters are stubs (`Stop.tsx:115`); rows without a controller show "Stop not available yet" (`Stop.tsx:130`) |
| Privacy statement ("what leaves this box") | Works, one conflict | `PrivacyCard.tsx:18-60`; still lists a Tailscale "hosted" mode, against founder decision D-044 (no Tailscale) |
| Tokens (create, rotate, revoke, agent tokens) | Works | `Tokens.tsx:1-93`; no expiry or scope picker in the screen (UNVERIFIED whether core accepts them) |
| Screen lock on the box | Works | `identity/screenlock.py` (swayidle idle timer, `onemind-display lock`) |
| Box-side hardening already in image | Works | apparmor (`debian-common.txt:26`), cryptsetup + TPM2 tools + fido2-tools (`:74-78`), sudo + openssh key-only (`:92`) |

## Compared with what people expect

- **1Password / Bitwarden (account security).** Expect: "new device signed in" email or push, list of devices with last-seen and location, "sign out everywhere", breach-style health report, emergency kit. Here: devices list and per-session revoke yes; alerts, sign-out-all, health score no.
- **Apple Settings > Privacy and Security / Google Security Checkup.** Expect: one checkup page with a score and fix buttons, per-app permission list, activity log you can search. Here: the Security overview lists status rows but does not tell you "do this next"; grants lists exist.
- **Home Assistant / Synology DSM Security Advisor.** Expect: automatic scan of weak settings, login-attempt log, auto-block of repeat offenders, push alerts. Here: throttling yes, scan and block list no.

## Gaps

Sizes: S under a day, M a few days, L a week or more.

| # | Gap | Why it matters daily | Size | Debian package or engine | Front-end work | Back-end work |
|---|---|---|---|---|---|---|
| 1 | Timed Stop is blocked in the screen | The one panic button should pause for 15 min or 1 h and come back by itself; today the owner must remember to resume | S | None needed: core already stores `expires_at` (`stop.py:43,301`) | Remove the "not available yet" branch, send `15m`/`1h` (`Stop.tsx:114`); show countdown | Test that expiry releases and audits the resume |
| 2 | Audit search, date filter, export | "What did the agent do last night?" needs filters and a file to keep | M | Engine is ours; for host events add `auditd` 4.0.2 | Filter bar (event, person, date) using existing API params; Export button (JSON/CSV) in `AuditTimeline` | `GET /v1/audit/export` streaming; CLI `onemind audit export` |
| 3 | New sign-in, failed-attempt and key-change alerts | Biggest "someone is in my box" signal; nothing tells the owner today | S-M | `apprise` 1.9.3 (main, BSD-2) for optional email/ntfy delivery; in-app Inbox already exists | Alert toggles in Notifications settings | Emit notification on login from new device, 5th failure, new passkey, token created (hooks near `service.py:168-179`) |
| 4 | Sign out all other sessions, and per-session "last seen / where" | Lost phone: one tap, not N | S | None | Button on `Account.tsx` sessions card | `DELETE /v1/auth/sessions?others=true` + audit |
| 5 | Box screen and Linux desktop have no fingerprint or key login | The Dell AIO is the permanent box; "passkeys on the Dell's screen" is on the not-built list | M-L | `libpam-u2f` 1.4.0 (YubiKey login), `fprintd` + `libpam-fprintd` 1.94.5, `pamtester` for tests; `libfido2-1` already via fido2-tools | Enrol-key page on the box kiosk; status in Security overview | Image adds PAM stack; first-boot proof; keep gateway rules the only authority |
| 6 | Windows Hello / Linux desktop approval check | Desktop app skips the check off macOS (`biometric.rs:10`) | M | Linux: `fprintd` (D-Bus). Windows: not Debian (OS API) | Tauri bridge per OS | none |
| 7 | Security checkup page with "fix this" | Turns 14 status rows into a to-do list for a non-technical owner | M | `lynis` 3.1.4 (host audit, main) as an optional deep scan | Score card, one-tap links to fixes in `SettingsSecurity.tsx` | `/v1/security/checkup` aggregates existing routes; optional lynis run as sandboxed job |
| 8 | Host-level audit (sudo, ssh logins, file watch) not in the owner's log | The chain covers the gateway only; the OS side is invisible | M | `auditd` 4.0.2 (GPL-2/LGPL), `aide` 0.19.1 (GPL-2+) for file changes | Show "Host events" tab in Activity | Ingest journald/auditd lines into the chain (read-only) |
| 9 | Plug-in USB guard (kiosk box) | A stranger plugging a keyboard into the Dell is a real risk | M | `usbguard` 1.1.3 (GPL-2+) | Allow/deny prompt as an approval | Rule store + audit |
| 10 | Approvals: history capped at 10, no search, no batch for low-risk | Heavy agent use creates queue fatigue | M | None | Paged history, "approve these 5 reads" with the same step-up | Batch endpoint reusing per-action checks |
| 11 | Stop place and "started by Legacy" filters are placeholders | Stop one room or only the AI's work | M | None | Wire real provenance (`Stop.tsx:115`) | Gateway reports place and starter on resources |
| 12 | Token scopes and expiry in the screen | Safe sharing with scripts and agents | S-M | None | Scope picker, expiry date in `Tokens.tsx` | Confirm `/v1/tokens` accepts them (UNVERIFIED) |
| 13 | Console password strength on the box | `sudo` uses the console password | S | `libpam-pwquality` 1.4.5 | Hint text in setup | PAM drop-in |
| 14 | Privacy card still offers Tailscale mode | Conflicts with D-044 | S | None | Remove or relabel `hosted` text (`PrivacyCard.tsx:18`) | Check `mesh` route enum |
| 15 | Fail2ban-style block list for ssh | Key-only ssh already; marginal | S | `fail2ban` 1.1.0-8 (GPL-2) | none | Low priority |

Not in Debian 13: Windows Hello, Touch ID bridges (OS APIs, not packages). `piper`-style traps do not apply here. polkitd 126 exists in main but the image deliberately omits it (`debian-common.txt:98`); its licence was not checked: UNVERIFIED.

## Licences of the packages recommended

| Package | Version | Section | Licence (Debian copyright file) | Note |
|---|---|---|---|---|
| apprise | 1.9.3-1 | main | BSD-2-Clause | Plain Python; sends only where the owner points it |
| libpam-u2f (src pam-u2f) | 1.4.0-1 | main | GPL-2+, GPL-3+, BSD-2-clause | Loaded by PAM; fine as separate process |
| fprintd / libpam-fprintd | 1.94.5-2 | main | GPL-2+ | |
| auditd (src audit) | 1:4.0.2-2+deb13u1 | main | GPL-2, LGPL-2.1 | |
| aide | 0.19.1-2+deb13u6 | main | GPL-2+ (plus a few custom, bsd-like) | |
| usbguard | 1.1.3+ds-3 | main | GPL-2+, GPL-3+ | |
| fail2ban | 1.1.0-8 | main | GPL (v2 stated in copyright text) | |
| lynis | 3.1.4-1 | main | not fetched: UNVERIFIED | Check before shipping |
| libpam-pwquality | 1.4.5-5 | main | not fetched: UNVERIFIED | |

No AGPL, non-free or patent-codec package here. All are in `main`. Keep GPL tools as separate programs the gateway calls, never linked into our Apache-2.0 code.

## The 5 most valuable fixes, as Codex tasks

**1. Timed Stop in the screen (S).**
- Goal: owner can Stop for 15 min, 1 hour or until resume; it ends by itself.
- Files: `dashboard/src/pages/Stop.tsx` (L114 branch), `dashboard/src/shell/stop/StopControls.tsx`, sdk body already has `duration` (`core/.../routers/stop.py:43`).
- Done when: choosing 15 minutes sends `duration: "15m"`, row shows "ends at HH:MM", and the held items resume after expiry with an audit record.
- Test: vitest for the picker and request body; core test with a fake clock past `expires_at` proving `_timed_hold` false and resume logged (`stop.py:76`).

**2. New sign-in and security-change alerts (S-M).**
- Goal: owner gets an Inbox notice (and optional ntfy/email through apprise) on new-device sign-in, 5 failed attempts, new passkey, new token.
- Files: `core/onemind_core/identity/service.py` (hooks near L168-179), `core/onemind_core/notifications/`, `dashboard/src/pages/Inbox.tsx` (NotificationSettings toggles).
- Done when: each event creates one notification with plain words and a link to Sessions; toggles persist.
- Test: core unit tests per event; dashboard test for toggles. Debian: add `apprise` only if the optional delivery is included, say why in the PR.

**3. Audit filters and export (M).**
- Goal: filter by person, event type and date; download JSON or CSV; CLI `onemind audit export`.
- Files: `dashboard/src/pages/Activity.tsx`, `ui/src/settings/AuditTimeline.tsx`, `core/onemind_core/routers/audit.py` (new export route), `cmd/onemind/cli/audit.go`.
- Done when: export of a date range matches the on-screen rows and the chain head hash is included in the file; non-owner gets 403.
- Test: core route test for filters and 403; Go test for the command; dashboard test for the filter bar.

**4. Sign out all other sessions plus session detail (S).**
- Goal: one button ends every session except this one; list shows last-seen.
- Files: `core/onemind_core/routers/identity.py` (L693-697 area), `dashboard/src/pages/Account.tsx` (L66-140), `cmd/onemind/cli/account.go`.
- Done when: other sessions get 401 on next call, current stays, audit entry written.
- Test: core test with two sessions; dashboard test with confirm dialog.

**5. Sign-in on the box's own screen with a YubiKey or fingerprint (M-L).**
- Goal: the Dell kiosk can unlock with a security key (libpam-u2f) and optional fingerprint (fprintd); owner enrols from Settings.
- Files: `os/rootfs/packages/debian-common.txt`, `os/rootfs/` PAM drop-ins, `core/onemind_core/identity/screenlock.py`, kiosk enrol screen, Security overview row.
- Done when: image boots, `pamtester` accepts an enrolled test key in the lab VM, and the gateway's approval rules still decide sensitive actions (the screen only proves presence).
- Test: first-boot check (new F-number) in `test/qemu/`, single-leg run first (train is not a debugger); size budget measured from `packages.txt`.

## Open questions for the founder

1. Should the box screen's key or fingerprint count as a verification level (L2) for approvals, or only unlock the screen? (Affects D-028/D-034.)
2. Do you want off-box alerts (email, ntfy) at all, given the offline-first rule, or in-app and phone push only?
3. Remove the Tailscale "hosted" option from the privacy card and mesh enum now (D-044), or keep until the new engine ships?
4. Is host-level logging (auditd, AIDE) wanted in the owner's audit chain, or kept separate as an expert tool?
5. Batch approvals for low-risk reads: allowed, or does every approval stay one-by-one?
6. Physical e-stop hardware is parked with robotics; confirm Stop stays software-only for now.
