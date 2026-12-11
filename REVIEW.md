Codex review: approve
Reviewed head `b83123cf8e7eab109de9b15940e36734ab82f348`

## MUST FIX

None.

## SHOULD FIX

None.

## NITS

None.

## Round-one findings and gate checks

- `core/onemind_core/boxbundle/envelope.py:134` and `:282`, `core/tests/test_boxbundle_envelope.py:164` — The reader now reports export-certificate refusal separately. The tests independently cover wrong purpose, wrong source instance, and a bad certificate signature under the pinned root. Each requires the certificate-stage message. The payload tamper and replay assertions still exercise payload authentication.
- `core/onemind_core/boxbundle/envelope.py:62`, `core/tests/test_boxbundle_envelope.py:102` — The result representation retains the box and timestamp while omitting the decrypted payload. The test confirms callers can still read the payload explicitly.
- `test/qemu/firstboot.py:952` — The results JSON now lists the recovery-bundle criteria. The current criteria SHA-256 matches the append-only registration in `d2b06f643`, committed before the probe in `d6af4291b`.
- This is the phase-2 envelope work in Refs #1287 and #234. The reader checks the owner-root pin, export certificate, header signature, and ciphertext digest before unlocking with either credential. The package exports the API and the reader accepts additive v1 minor versions. The production diff adds offline functions with no routes, host writes, approval actions, dashboard calls, or logging. D-027 and D-028 apply at the future owner-only export and import entry points, which the PR lists as remaining integration. The passphrase KDF matches the RFC's second recommended profile, and the hybrid recipient uses the pinned library's HPKE API. [RFC 9106 §4](https://www.rfc-editor.org/rfc/rfc9106.html#section-4) · [Cryptography 50.0.2 HPKE](https://cryptography.io/en/50.0.2/hazmat/primitives/hpke/)
- The prospective merge includes the inherited per-kind destination allow-list, newer-minor handling, and transactional apply. Verified in `sdk/schema/onemind.box-bundle.schema.json:171`, `core/onemind_core/boxbundle/manifest.py:163`, and `core/onemind_core/boxbundle/box_config.py:106` and `:236`. The merged tests cover valid peer destinations, newer-minor fields, and rollback when the second database write fails.
- The inherited D-028 mismatch remains at `docs/architecture/BOX-EXPORT-IMPORT.md:251`. The current target omits the printed-kit fallback for an owner who lost an existing L2 key. The same document at `:289` and the #1287 description still overstate the phase-1 round trip. The test verifies box settings and update policy and leaves destinations empty. The old founder-note reference in #1287 and the #1309 nits about scheme-less URL credentials, nested manifest fields, new destination kinds, and duplicated upserts also remain on the target. Resolve the D-028 wording before wiring import. [PR #1287](https://github.com/onemindos/ONEMINDOS/pull/1287)
- Exactly one fragment at `changes/claude-recovery-bundle-crypto.md:1`. The PR body and all five commits use `Refs`. Every commit has a `Signed-off-by` trailer and ends with the requested Codex co-author line. The diff adds tests without weakening or skipping existing coverage and contains no changes under `docs/`, to `CHANGELOG.md`, or to the dashboard or SDK.

## What I ran

- `gh pr checks 1330` before testing and again afterward. Hygiene and merge-gate passed. Structured status showed `CANCELLED` for lint, unit, changes, and DCO, which the text view rendered as `fail`. Core and image checks skipped on the draft. GitHub rate-limited access to the job logs. The author reports F17 passing on Debian 13 in QEMU and F15 failing in that same run. I did not rerun the image build or QEMU boot. [PR checks](https://github.com/onemindos/ONEMINDOS/pull/1330/checks) · [PR test evidence](https://github.com/onemindos/ONEMINDOS/pull/1330)
- The primary worktree fetch hit the read-only `.git/FETCH_HEAD`. The fetch succeeded in a disposable clone and verified target `8d62c9a9a452e6f4c5163919ceb8e069cb35be5a`. Reviewed `git diff origin/claude/config-as-code...HEAD` from merge base `5d570c57e7d38de161b2af0697d0c3ec4e5cf85e`. `git diff --check` passed, the requested sign-off log showed all five commits, and `git merge-tree` reported no conflicts.
- Through `om-remote` on Linux with Node 22, `uv lock --project core --check` passed. The envelope, box-bundle, backups, and wiring files ran with `uv run --frozen pytest -q`. **79 passed** on the reviewed head and **90 passed** on the prospective merge. The prospective merge also passed `make lint`, `python3 -I scripts/app-taxonomy.py --check`, and `python3 -I scripts/changes.py check` for **530 fragments**.
- Regression checks in disposable worker copies. Reverting the new certificate-error mapping failed all **3** certificate tests. Removing the purpose check, source check, and certificate-signature verification one at a time also failed the respective test at its expected message assertion. Reverting `field(repr=False)` failed the representation test and exposed its synthetic payload. Restored code matched the reviewed blob and passed all **16** envelope tests.
- Linux `ONEMIND_REQUIRE_SYSTEMD_ANALYZE=1 python3 -I -m unittest discover -s test/unit` ran **1,404** tests with **30** skips and zero failures. The gateway-venv reruns covered **63** first-boot tests with **1** skip, **13** rescue-install tests, and **10** starting tests, all with zero failures. The worker helper used temporary lock storage and disabled the Mac fallback.
