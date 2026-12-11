Codex review: approve
Reviewed head: ec0ffdccf9cb8e87c260c767be7776884f74cb73 (PR #1141, round 2)

## MUST FIX

None.

## SHOULD FIX

None.

## NITS

- `research-output/evidence/lab/acct-kanidm/UMB-ACCT-1-RESULTS.md:68–69` could distinguish the browser's explicit RP ID error from the server's HTTP 403 and limit the subdomain statement to the tested name. Kanidm scopes the credential-update cookie to its configured domain and returns 403 for a missing cookie on this route. That is consistent with the enrolment observation. The transcript captures the HTTP status and zero credentials. [PK-5 transcript](research-output/evidence/lab/acct-kanidm/run-2/PK-5.txt#L16) · [Kanidm cookie scope](https://github.com/kanidm/kanidm/blob/v1.12.0/server/core/src/https/views/cookies.rs#L8-L19) · [Kanidm passkey handler](https://github.com/kanidm/kanidm/blob/v1.12.0/server/core/src/https/views/reset.rs#L547-L566) · [Kanidm missing-cookie response](https://github.com/kanidm/kanidm/blob/v1.12.0/server/core/src/https/views/reset.rs#L1361-L1375)
- `research-output/evidence/lab/acct-kanidm/UMB-ACCT-1-RESULTS.md:118,124` documents the recertification and explains how to inspect the early evidence. The original setup script remains unavailable in the checked-in evidence. Keep this reproduction limit visible.
- `research-output/evidence/lab/acct-kanidm/run-2/tools/lib.sh:9` and other lab helpers still have SC2034 warnings for variables used across sourced scripts. The previous unused loop variable in `pk2.sh` and the whitespace in `pk3.sh` and `recert.sh` are fixed. The 30 remaining whitespace hits are in captured transcripts, for example `run-2/AK-1.txt:14`.

## Earlier findings and gate checks

- `changes/claude-lab-umb-acct-1.md:5–7`, `research-output/evidence/lab/acct-kanidm/UMB-ACCT-1-RESULTS.md:2–26,89–103,128`, `run-2/results.json:26,48–54`, and the PR description now leave F-33 open for Zeus pending pre-registered UMB-ACCT-13. They disclose the virtual authenticator, simulated paths, and self-attested plan. The prose drops the architectural conclusion that a per-domain fallback is unavailable. Related Origin Requests share a common RP ID and remain untested. The founder preference is explicitly marked UNVERIFIED, and the release date, severity and purpose have an upstream citation. [PR description](https://github.com/onemindos/ONEMINDOS/pull/1141) · [WebAuthn Level 3 §5.11](https://www.w3.org/TR/webauthn-3/#sctn-related-origins) · [Kanidm v1.12.1 release](https://github.com/kanidm/kanidm/releases/tag/v1.12.1)
- `research-output/evidence/lab/acct-kanidm/UMB-ACCT-1-RESULTS.md:56,77,86,104,118–124` addresses the prior evidence nits about link-local MAC-derived addresses, boot ID, units, inferred offline-start cause and VM retention. The report identifies the earlier passing PK attempts and the extra owner credential, which is corroborated by `run-2/attempt-2/PK-6.txt`. The 26,669-byte backup figure matches `run-2/AK-7.txt:27`. All 24 shell scripts have SPDX headers and shebangs.
- `research-output/evidence/lab/acct-kanidm/run-2/tools/wa.py:118–125,225–234` requires the recorded RP ID refusal for sign-in and the specific enrolment endpoint's 403 with zero credentials. `tools/lib.sh:11–23` and `tools/pk3.sh:17–22` propagate failures after logging. The original lab transcripts are byte-identical to those in the first Opus-reviewed head. The regressions exercise the new driver and wrapper behavior using those transcripts and simulated faults. No existing test was weakened or skipped by the PR.
- `research-output/evidence/lab/acct-kanidm/run-2/PK-2.txt:41–49` and `PK-7.txt:47–56` support offline enrolment and sign-in with the same credential after restore. `AK-8.txt:3` records the reused TOTP being accepted twice. It remains an explicit failure of the third UMB-ACCT-1 criterion, and `in-review` is accurate. Reset-token reuse, expired-session rejection and OIDC revocation in the tested flows are consistent with `AK-5.txt`, `AK-6.txt` and `AK-10.txt`.
- The three-dot diff contains only lab evidence and helpers plus one change fragment (68 files, 4,170 added lines). No product code, approval routes, dashboard calls, docs, changelog or status files changed. The lab uses direct Kanidm operations inside isolated guests and adds no OneMind AI actuation or approval bypass. No committed secrets, private network addresses or developer-host paths were found. The address scan found the documented lab-only ranges and the disclosed virtual-NIC link-local addresses.
- All four commits have author-matching Signed-off-by trailers. The latest commit ends with the requested Codex co-author trailer. The earlier commits retain their original trailers. The PR body uses `Refs #236`, has the `large` label and targets `release/next`. I read the Builder Briefing from the fetched base because the PR branch predates that file.

## What I ran

- `gh pr checks 1141` before independent testing and again during review. Changes, DCO, hygiene, lint and merge-gate passed. MQTT bridge and RAUC jobs were path-skipped by CI. The Linux unit job was still running. [CI run](https://github.com/onemindos/ONEMINDOS/actions/runs/46106710766)
- `git fetch origin release/next`, the three-dot diff and `git log --format='%h %(trailers:key=Signed-off-by)' origin/release/next..HEAD`. The fetched base and remote-tracking ref agreed at `4c968ba488fab0522db238aa8f90fb35700012b8`. The PR head matched the checked-out SHA.
- Local quick fallback, `uv run --no-project --no-cache --with selenium==4.31.0 python -IB research-output/evidence/lab/acct-kanidm/run-2/tools/test_pk5.py -v`. All 3 tests passed in 0.218 s. This ran the mocked regression file only.
- Independently rolled back fixes in temporary copies and reran that same test file. Restoring the previous `wa.py` made four sign-in cases fail because unrelated outcomes were counted as refusals. Restoring the previous `lib.sh` and `pk3.sh` made both shell cases fail because the wrapper returned 0 instead of 17. Removing only the enrolment endpoint and HTTP status predicate made three enrolment cases fail. With the reviewed files restored, all three tests passed again.
- The Linux-guarded `om-remote` invocation hit sandbox write denials on its shared slot cache. I stopped it before any suite ran. I ran no heavy suites or builds locally and did not rerun the browser/VM lab.
- The SHA-256 manifest verified all 65 listed files and covered the complete payload. The fragment checker passed all 450 fragments. `bash -n` passed for all 24 shell scripts. Targeted ShellCheck passed for `pk3.sh` with its sourced helper. The full lab-shell scan returned SC2034 warnings only. Gitleaks found no leaks in the evidence directory or the four-commit range. `git diff --check` was clean for the round-two commit and reported the 30 transcript whitespace hits for the whole PR.

Only this review file was written to the checkout. No changes were committed, pushed or posted to GitHub.
