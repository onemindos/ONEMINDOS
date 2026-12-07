# Calls, Messages, Mail, Contacts, Calendar, Notes, Feed, Inbox: daily-use audit

Read-only audit of the repo checkout on 2026-12-07. Not legal advice (licences are listed so Zeus can ask a lawyer). Every Debian name, version, section and size comes from the shared Debian 13 index; licences come from Debian's own copyright files.

## The answer

**Is it daily-use ready? No. Score 3 out of 10.** The "write it down" apps are good: Notes, Calendar (single events) and the notification Inbox work with real data. The "talk to people" apps are not usable for a normal day yet:

- **Messages** has no chat engine inside the image. It needs a separate Synapse container that the repo calls "development" only (`deploy/messages/README.md:3`). Out of the box it says "not set up" (`dashboard/src/apps/messages/Messages.tsx:82`).
- **Mail** copies the 20 newest Inbox mails as plain text, only when you press Sync, and every outgoing mail needs an owner approval (`core/onemind_core/builtin_apps/mail/transport.py:14`, `service.py:164`).
- **Calls** work only person to person on the dashboard, from memory, with no ring, no history and no phone-app calling (`calls/__init__.py:119`, `mobile/src/apps/calls/CallsApp.tsx:9`).
- **None of the three alerts you**: no call, mail or message creates an Inbox item or a phone push (grep for notify/ingest in those files finds nothing).

Per-app scores: Notes 7, Inbox/notifications 7, Calendar 5, Contacts 4, Feed 4 (it is the box audit log, not a social feed), Mail 3, Calls 3, Messages 2.

Three terms: **IMAP** = the standard way a mail app reads a mailbox; **CalDAV/CardDAV** = the standard ways phones sync calendars and contacts; **Matrix / XMPP** = two open chat protocols (a "homeserver" is the program that stores the chats).

## How each app works (screen to SDK call to gateway route to real effect)

| App | Path | Real effect |
|---|---|---|
| Calls | `CallsScreen.tsx:16` polls `GET /v1/calls` every 2 s; dial posts `calls.signal` (`:139`) | Gateway keeps live calls in a Python dict (`calls/__init__.py:119`); browser opens WebRTC media; audio/video relays through Debian's coturn with a signed short-lived password (`:2-7`). 30 min cap, 16 live calls (`:32-34`) |
| Messages | `Messages.tsx:34` polls `GET /v1/messages/chat` every 5 s; send is `POST` (`:75`) | `routers/messages_chat.py` to `builtin_apps/messages/matrix.py:187` (a Matrix PUT to a local homeserver at a loopback address, `:19-37`) |
| Mail | `mail/presentation.tsx:26-42` Sync button; compose posts `/v1/mail/requests` (`:80`) | `service.py:67` reads IMAP over TLS (`transport.py:38-65`); send goes through an approval (`service.py:164`) then SMTP (`transport.py:79-94`). Password sealed in the Vault |
| Contacts | generic record list + `contacts/presentation.tsx` | One JSON record: phone, email, address, notes (`contacts/record.py:13-18`) |
| Calendar | `calendar/presentation.tsx` day/week/month + search | Record with start, end, one reminder (`calendar/record.py:12-18`); a 30-second sweep posts the reminder to the Inbox (`reminders.py:46-55`) |
| Notes | `notes/presentation.tsx:42-69` Markdown write/preview | Markdown file plus edit history (`notes/record.py:12-16`), up to 10 attachments of 180 KiB (`attachments.py:16-17`) |
| Feed | `feed/Feed.tsx:40-50` | Last 200 rows of the audit log, filter by kind/place/node |
| Inbox | `pages/Inbox.tsx:42` polls every 30 s | Notifications, channels (ntfy/UnifiedPush, webhook, email, SMS, `:24-29`), phone push (encrypted, text fetched from the box, `notify/channels.py:3-17`), quiet hours and digest (`notify/routing.py:2-19`) |
| CLI | `cmd/onemind/cli/{calls,messages,mail,calendar,notify}.go` | `calls dial/end`, `messages list/read`, `mail sync`, `calendar agenda`, `notify channel/test` |
| Phone | `mobile/src/apps/{messages,calendar,contacts,records}` | Messages and record screens are native; Calls only opens the browser (`CallsApp.tsx:9-14`); no Mail screen found under `mobile/src/apps` |

## Works today

| Feature | Status | Evidence |
|---|---|---|
| Voice and video call between two signed-in adults, through the box's own relay | Works with real data, dashboard only | `CallsScreen.tsx:139-140`, `calls/__init__.py:2-7`; coturn is in the image (`os/rootfs/packages/debian-common.txt:40`) |
| Calls refuse to dial when the relay is not set up, with a plain reason | Works | `CallsScreen.tsx:130-135` |
| Matrix chat: create private room, invite, accept, send, read 50 at a time | Partly: code real, engine not in image | `Messages.tsx:64-113`, `matrix.py:130-189`, `deploy/messages/README.md:3` |
| Mail: add IMAP/SMTP account (sealed password), sync, read, search, share one mail with one agent | Partly | `mail/presentation.tsx:53-106`, `service.py:67`, `:182-196` |
| Mail send with owner approval | Works, but one approval per mail | `service.py:224` |
| Contacts: add/edit, tap to call (`tel:`) or email (`mailto:`) | Works (basic) | `contacts/presentation.tsx:13-18` |
| Calendar: day/week/month, search, one inbox reminder, CLI agenda | Works (basic) | `calendar/presentation.tsx:94-150`, `calendar.go:25` |
| Notes: Markdown, history, attachments, place and tag filters, recorder notes | Works | `notes/presentation.tsx:71-82` |
| Notification Inbox, channels, phone push, quiet hours, digest, per-topic delivery | Works | `Inbox.tsx`, `notify/channels.py`, `routing.py` |
| Phone Move-in of contacts and calendar from `.vcf`/`.ics` or the phone's own books | Works on the phone | `mobile/src/move/readers.ts:94-97` |
| Radicale CalDAV/CardDAV server, behind the gateway with app passwords | Works as a server, but empty and unconnected to the apps | `files/pim_dav.py:34-38`, `os/rootfs/layers/onemind/usr/lib/onemind/radicale.ini`; no code in `core/onemind_core` links it to the Calendar or Contacts records (grep) |

## What people expect (reference products)

- **Calls and chat:** Signal, Element (Matrix), WhatsApp. They expect: ring on the phone when locked, missed-call list, group chats, photos and files, read marks, notifications, history that syncs to every device.
- **Mail:** Thunderbird, Fastmail, Apple Mail. They expect: automatic fetch, folders, threads, reply and forward, attachments, HTML mail, search across everything, drafts, signatures.
- **People and time:** Apple/Google Calendar and Contacts, Nextcloud. They expect: repeating events, invitations, several calendars, the same data on phone and laptop through CalDAV/CardDAV, birthdays, groups, photos, merge duplicates.
- **Notes and alerts:** Apple Notes/Obsidian, and a phone notification shade. They expect: search, folders, pinned notes, share; a message arriving means a buzz.

## Gaps

Size: S under a day, M a few days, L a week or more.

| # | Gap | Why it matters daily | Size | Debian 13 package or engine | Front-end work | Back-end work |
|---|---|---|---|---|---|---|
| 1 | No alert when a call, message or mail arrives (and no ring) | You miss everything unless the page is open | M | none needed: reuse the existing notify catalogue and push (`notify/catalogue.py`); ntfy 2.11.0-2 (main, 14.76 MB) is only for a self-run push relay | Ring sound and "incoming call" banner on dashboard; phone shows push | `notify.ingest` calls in `calls/__init__.py`, `matrix.py` poll, `mail sync`; new topics |
| 2 | Calendar and Contacts are not on Radicale, so phones and laptops cannot sync them | "Put it on my phone" is the first thing people try | L | radicale 3.5.3-1 (in image); python3-icalendar 6.0.1-2; python3-vobject 0.9.8+dfsg-2; vdirsyncer 0.19.3-3 (main) | Show "Connect a phone" page: URL and app password | Mirror or move records to `.ics`/`.vcf` in Radicale's folder, two-way |
| 3 | Mail only fetches on a button, 20 newest, plain text only | A mailbox you must refresh by hand is not a mailbox | L | isync 1.5.1-1 (mbsync, 0.29 MB) or dovecot-imapd 1:2.4.1+dfsg1-6+deb13u7 (9.53 MB core); keep Python imaplib for small jobs | Folders, threads, HTML-safe view, attachments, mark read | Timer sync, folder list, bigger window, store attachments, `notmuch` 0.39-1 for fast search |
| 4 | Mail send needs an approval for every message; no reply/forward/drafts | Writing ten mails = ten approvals | M | none (policy, not package); msmtp 1.8.28-3 already in image | Reply/forward, drafts; "allow this account to send to my contacts" rule | Approval-policy rule for `mail.send` (owner stays able to revoke) |
| 5 | Messages has no engine in the image | Chat does not start; "not set up" | L | **No Matrix homeserver in Debian 13** (matrix-synapse, conduit, dendrite, tuwunel: not in trixie). Debian does have prosody 13.0.1-1+deb131u (main, XMPP, MIT) and ejabberd 24.12-3+deb13u2 | Group rooms, photos, unread counts | Either ship Synapse as a pinned container (as `deploy/engines.yaml` does) or rewrite `matrix.py` for XMPP. Founder decision |
| 6 | Messages: text only, no unread count, no push, polls | No photos, no "new" dots | M | none (Matrix API); python3-mautrix (not checked) | Unread badges, image send, typing | Media upload route, `/sync` token instead of polling |
| 7 | Calls: browser only, no history, no missed calls, one-to-one | Phone cannot call; nothing remembered | L | coturn 4.6.1-2 (in image); baresip-core 1.1.0-3 (main, SIP, 2.20 MB) only if SIP desk phones are wanted | Call log screen; phone in-app call (WebRTC native module) | Table `calls_log`; persist `LiveCall`; missed-call event |
| 8 | Calendar: no repeating events, invites, several calendars, ics import/export on the box | Birthdays, weekly meetings, school runs | M | python3-icalendar 6.0.1-2 (RRULE repeat rules) | Repeat picker, calendar colours, import button | Recurrence in `record.py`; expand in `reminders.py` and the CLI |
| 9 | Contacts: one phone and one email, no photo, groups, birthdays, merge, import `.vcf` on the dashboard | Real people have several numbers | M | python3-vobject 0.9.8+dfsg-2; python3-phonenumbers 8.12.57-4 (20.90 MB) or libphonenumber8 8.13.51+ds-4.2 (0.80 MB) | Multi-field editor, group chips, import | New contact schema version (`PREFIX`, `contact.py:10`) |
| 10 | Spam and phishing filtering on fetched mail | Unfiltered inbox is unusable | M | rspamd 3.12.1-1 (15.84 MB, Apache-2.0 and BSD parts); sieve rules via dovecot-sieve (1.34 MB) | "Junk" folder, report button | Score mail on sync |
| 11 | SMS and voicemail from a SIM | Daily-use "phone" job | L | modemmanager 1.24.0-1+deb13u1 (4.61 MB), gammu-smsd 1.42.0-10 (0.27 MB), vvmd 1.1-1 | SMS thread view, voicemail list | Needs a modem and hardware tests; park until a device exists |
| 12 | Notes: search is plain text, no folders, no sharing link, no phone Markdown preview | Notes pile up | S/M | none; notmuch is not for notes | Folders, pin | Tags already exist (`filterByPlaceAndTag`) |
| 13 | Feed is the audit log, not a news or family feed | Name promises more than it does | S | none | Rename "Box events", or give a real feed | none |

## The five most valuable fixes, in order

### 1. Alerts for calls, messages and mail (gap 1, size M)
- **Goal:** a person hears and sees when someone calls, writes or mails them, on the dashboard and the phone.
- **Files:** `core/onemind_core/notify/catalogue.py` (three new `Spec` rows: `calls.incoming`, `messages.new`, `mail.new`); `core/onemind_core/builtin_apps/calls/__init__.py` (`dial`); `core/onemind_core/builtin_apps/mail/service.py` (`sync`); `dashboard/src/apps/calls/CallsScreen.tsx` (ring sound); `changes/<branch>.md`.
- **Done when:** dialling person B puts an Inbox item and a phone push on B within 5 seconds; a sync that imports mail posts one summary item (not one per mail); quiet hours still hold them.
- **Test:** `core/tests/test_calls.py` and `test_mail.py` assert one `ingest` call with the right audience; a dashboard test for the ring state. Content level stays "title" (no mail body in a push).

### 2. Calendar and Contacts on Radicale (gap 2, size L, split into two PRs)
- **Goal:** add the box to a phone with a standard CalDAV/CardDAV app and see the same events and people, both ways.
- **Files:** new `core/onemind_core/builtin_apps/calendar/dav_sync.py` and `contacts/dav_sync.py` (use python3-icalendar and python3-vobject; add both to `os/rootfs/packages/debian-common.txt`, Debian-native); `files/pim_dav.py` (read the folder the same way); `dashboard/src/pages` "Connect a phone" card showing `/.well-known/caldav` and an app password link.
- **Done when:** an event made in the dashboard shows in a CalDAV client on the lab VM; an event made in the client shows in the dashboard in under 1 minute; edits on both sides do not duplicate.
- **Test:** `core/tests/test_pim_dav.py` extended; a round-trip test with `python3-caldav` (1.3.9-1, main) as the test client; `.ics` fixtures including a repeating event.

### 3. Mail that fetches itself and keeps more (gap 3, size L)
- **Goal:** new mail arrives without pressing Sync; read the last 500; see attachments and folders.
- **Files:** `core/onemind_core/builtin_apps/mail/transport.py` (batch and folder list), `service.py` (timer sync like the calendar sweep, `reminders.py:49-67`), `mail/presentation.tsx` (folder list, attachment list, remove "Nothing is fetched until you ask", `:161`).
- **Done when:** a test IMAP server gets a new mail and it shows in the dashboard within 5 minutes, unread state kept, attachments saved beside the `.eml` original, the 256 KiB cap raised with an explicit limit.
- **Test:** `core/tests/test_mail.py` with a fake IMAP server (already patterned there); new case for UIDVALIDITY change. Decide first (question 3) whether to try Debian's isync, which reads by itself on a timer, or stay with Python `imaplib`.

### 4. Pick and ship one chat engine (gap 5, size L)
- **Goal:** Messages works on a fresh box without the "development" container recipe.
- **Files:** `deploy/engines.yaml`, `deploy/messages/*`, `os/rootfs/` (unit and package list), `core/onemind_core/builtin_apps/messages/matrix.py` (unchanged if Matrix; rewritten behind the same `Chat` model if XMPP), `docs/learning/f3-messages-engine.md`.
- **Done when:** on the lab VM two people activate Messages, chat, restart the box, and history is still there; the backup set includes the engine's data.
- **Test:** the integration steps already written in `deploy/messages/README.md` ("two real gateway sessions ... third cannot read their room"); a boot test in `test/qemu`.

### 5. Calls: history, missed calls, and a phone path (gap 7, size L, first PR size M)
- **Goal:** a call log and missed-call alerts first; calling from the phone app second.
- **Files:** `core/onemind_core/builtin_apps/calls/__init__.py` (write a row at end of every call, add a table and `GET /v1/calls/history`), `dashboard/src/apps/calls/CallsScreen.tsx` (history list and "call back"), `mobile/src/apps/calls/CallsApp.tsx` (show history; keep the browser handoff for media until a native module exists).
- **Done when:** a declined, missed and completed call each appear in the log with time and length for both people, and survive a gateway restart.
- **Test:** `core/tests/test_calls.py` (timeouts at `IDLE_TTL`, `calls/__init__.py:33`); `peer.test.ts` untouched; mobile test for the log screen.

## What not to build (found in this audit)
- A second SIP phone system (Asterisk, Kamailio): they are in Debian but add a whole telephone exchange; WebRTC through coturn already works.
- Webmail (roundcube, sogo): another full app beside ours; use the standard protocols instead.

## Licences of the packages recommended most (from Debian copyright files)

| Package | Section | Licence recorded by Debian | Flag |
|---|---|---|---|
| radicale | main | GPL-3+ | Strong copyleft, but it runs as a separate program (already shipped) |
| coturn | main | BSD-3-clause, Expat, some GPL-3+ files | Fine, in image |
| python3-icalendar (source python-icalendar) | main | BSD-2-clause, ZPL-2.1, some GPL-3+ files | Check the GPL files before linking into the gateway |
| python3-vobject (source python-vobject) | main | Apache-2.0, Expat | Fine |
| python3-phonenumbers / libphonenumber8 | main | Apache-2.0 | Fine |
| vdirsyncer | main | BSD-3-clause, Expat, GPL-3+ | Separate program: fine |
| isync | main | GPL-2+ | Separate program: fine |
| dovecot (imapd, sieve) | main | MIT, BSD-3-Clause, LGPL-2.1, some GPL-2+/GPL-3+ | Mostly permissive |
| postfix | main | Eclipse Public License 2.0 or IBM Public License 1.0 | Fine |
| notmuch | main | GPL-3+ | Separate program: fine |
| rspamd | main | Expat, BSD-2/3, Apache-2.0, public domain, Zlib | Fine |
| prosody | main | Expat, BSD-3, one GPL-2.0 file, public domain | Fine |
| ntfy | main | Apache-2.0 or GPL-2 | Fine |
| gammu, modemmanager | main | GPL-2/GPL-2+/GPL-3+, LGPL-2.0+ | Separate programs |
| baresip | main | BSD-3-clause, some GPL-2/GPL-3+ | Fine |
| msmtp (in image) | main | GPL-3+, GPL-2+ | Separate program |
| Synapse (not Debian; `deploy/engines.yaml`) | not in Debian 13 | AGPL-3.0-or-later | AGPL: network users can ask for source of any change; run unmodified and separate, as today |
| Khal, python3-icalendar GPL parts, Dovecot per-file exceptions | n/a | UNVERIFIED in detail (khal copyright file did not load) | Not recommended anyway (khal) |

## Open questions for the founder

1. **Chat engine.** Matrix (Synapse, AGPL, not in Debian, many apps and phones already speak it) or XMPP (Prosody, in Debian, MIT, lighter, fewer modern clients)? This breaks the "Debian native first" rule one way or the other. Recommendation: keep Matrix as a separate container, record why in `deploy/engines.yaml`, and re-check when Debian gets a Matrix server.
2. **Phone sync for Calendar and Contacts.** Should Radicale be the one true store (apps read from it) or a copy of the records? One store is simpler but a big move; a copy ships faster. Which do you want?
3. **Mail.** Keep "your mail stays at Gmail/Fastmail and we copy it" (today), or also offer a mailbox that lives on the box (Postfix and Dovecot)? The second needs a domain and public mail rules; the repo already decided it is a later Market option (`docs/learning/f2-mail-engine.md`).
4. **Approvals for mail.** Is one approval per sent mail what you want, or a rule such as "mails to my contacts are fine"? This is a safety decision, not a code one.
5. **Calls on the phone.** Is a browser handoff acceptable for now, or is a native in-app call a launch requirement? Native is the largest single item here.
6. **Feed.** Keep the audit-log feed under the name "Feed", or rename and build a real feed later?
7. **Scope for Codex.** Fixes 1 and 5 (first half) are safe to start now with no decision needed; 2, 3 and 4 wait on questions 2, 3 and 1.
