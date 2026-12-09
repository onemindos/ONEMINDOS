<!-- SPDX-License-Identifier: Apache-2.0 -->
# Customer bug reports: how OneMind fixes a bug on a device we do not own

**Founder request, 2026-12-08:** "document this for customer reports; when we deploy it live we will need this pipeline." It extends the live pipeline (`docs/leap/PIPELINE.md`: live-bug issue → diagnostics → reproduce in the lab → failing test first → fix → train → update) from the founder's own devices to every customer's box.
**First real case:** live bug #1849. The founder's Dell Inspiron 24 7459 all-in-one has two graphics chips (Intel drives the panel, an NVIDIA GeForce 940MX sits beside it). After a clean install the box ran fine, but its own screen fell back to a sign-in prompt nobody can use instead of showing the dashboard.

## Why this is normal
No OS company owns every PC. Debian, Ubuntu and Home Assistant all fix most hardware bugs on machines they have never touched. What makes it work is getting good facts from the user's box, then reproducing the *class* of hardware, not the exact unit.

## The six steps
| Step | What happens | Tools |
|---|---|---|
| 1. Facts from the box | The owner taps **Send diagnostics** (opt-in, owner-approved, no personal data). The bundle holds the system journal for the failing service, the hardware list (`lspci`, `lsusb`, DRM/display state), the OneMind version and the boot log. | box-side diagnostics bundle (to finish; #1849 is the trigger), `live-bug` issue label |
| 2. Name the hardware class | Turn "a 2017 Dell" into "Intel + NVIDIA two-chip PC with nouveau". One fix then covers every machine of that class. | the bundle, the hardware database below |
| 3. Reproduce without the device | Make it fail on demand in the **x86 lab** (Proxmox VM): for #1849, a VM with a second, failing display device. If a VM cannot show it, buy a used machine of the same class for the hardware lab (often under $100). | x86 lab VM 702, hardware lab (worklist #71, labgrid) |
| 4. Failing test first | Write the test that fails the way the customer's box did; the fix makes it pass; it stays in CI so the bug never returns. | unit tests, QEMU criteria (append-only) |
| 5. Ship safely | The fix rides the next signed release: canary boxes first, then everyone (staged rollout). The customer's box updates itself; we ask them to confirm. | release pipeline, TUF channel, staged rollout |
| 6. Learn from it | Add the hardware class to the supported-hardware list and, where it matters, to the hardware lab. | supported-hardware list (to create) |

## Two additions this case showed we need
1. **`hw-probe` (Debian package): an anonymous hardware report, with the owner's OK.** It sends the hardware list (no personal files) to the public Linux hardware database, so we learn which PCs our users have and which drivers work before anyone files a bug. Off by default; asked once during setup; one switch in Settings. Debian-native: `hw-probe` is in Debian.
2. **A safe screen fallback.** If the screen session (kiosk or desktop) fails, the box shows a plain full-screen page with its name, its address and a QR code ("open this on your phone or computer"), never a dead-end sign-in. A customer with a broken screen session can always reach setup and send diagnostics from another device. The greeter's sign-in is only for the optional desktop session, not the owner's way in.

## What the owner sees (target)
- Screen session fails → the safe screen with the address and QR code.
- Phone or computer → the dashboard → **Settings → Help → Send diagnostics** → a short description → sent; they get a report number.
- A few days later → an update arrives → the screen works → "Did this fix it?" yes or no.

## Rules that keep it trustworthy
- Diagnostics leave the box only with the owner's approval, show exactly what is sent, and hold no files, passwords, keys, tokens or location.
- AI is read-only on customer (live) devices: it reads the bundle; every fix goes through tests and a signed release, never a live change on the customer's box.
- Public issues never contain service tags, serial numbers, addresses or personal data; the bundle stays private to the team.

## Status (2026-12-08)
| Piece | State |
|---|---|
| live-bug issue + lab → release pipeline | works (used for #1849) |
| box-side diagnostics bundle + Send diagnostics | to finish |
| safe screen fallback | to build (with the #1849 fix) |
| `hw-probe` opt-in | to add |
| supported-hardware list | to create |
| hardware lab (labgrid) | planned, worklist #71 |
