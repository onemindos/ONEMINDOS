---
pr: pending
branch: ma/fx-contact-side-screens
---
The contact's side of recovery and legacy (final review F-01 and F-02). A person invited to be someone's recovery contact or legacy contact can now accept the invite, see the recoveries or claims of their owner, confirm a recovery by picking the number on the owner's screen or cancel it, read notices, step down and, for legacy, file a claim, confirm another contact's claim and download the export. It is a new card under Settings, Account in the dashboard and `onemind recovery contact` and `onemind legacy contact` on the command line. The contact key is made on the person's own device and signs the proofs the gateway already checks; the contact token reaches only the contact routes. Nothing is approved for anyone: the person types or picks. The two surface-parity exemption groups for these routes are removed.

Second review (V-1606): in the dashboard the contact token and key live in a per-person IndexedDB vault (the key is a non-extractable WebCrypto key), are cleared at sign-out and lock, and the old shared localStorage entry is deleted. The legacy access key is shown once and never saved, in the dashboard or the CLI; `claim` asks for `--access-key`. Still open: a contact flow for people with no account on the box (rv1 F-01, F-02 on the phone).
