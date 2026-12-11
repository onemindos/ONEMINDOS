Codex review: changes
Reviewed head `7b2c1a5b9e2e0cb562dbed384f073830b1879e6e` for PR #1301, round 2. The `release/next` tip was `4c968ba488fab0522db238aa8f90fb35700012b8` and the merge base was `7a4bca04ec11181b3b85b0002d3e7401e91e1a90`. Gate scope is D-032 rule 5 and #1293.

## MUST FIX

- `scripts/check-engines.py:75` and `test/unit/test_engines.py:62` — The environment pin check still accepts assignments that leave the pin empty at runtime. In an isolated copy of the tracked files, I replaced the live pin at `deploy/pins.env:62` with `RESTIC_VERSION="${UNSET_RESTIC_VERSION:-}"`. The checker returned no errors, and `/bin/sh` confirmed the assigned value was empty. Keeping the correct pin and appending `RESTIC_VERSION=${UNSET_RESTIC_VERSION:-}` also returned no errors because the regex ignored the later assignment. `deploy/backup.sh:29` uses the resulting value in its cache path. Limit the offline check to the supported literal assignment syntax and reject an unsupported assignment to the selected key. Add regression cases for both forms.

## SHOULD FIX

- `scripts/check-engines.py:70` and `deploy/engines.yaml:67` — The non-environment check still treats a comment as a live pin. I commented out the only go-pmtiles `image:` declaration at `apps/offline-maps/manifests/deployment.yaml:89` in the isolated copy, and the checker still reported success. The image scan covers `deploy/`, so the manifest selector is the only check on this particular pin. Require an active image declaration for this selector and add a comment-only regression case.
- `changes/feat-engine-register.md:5` — The PR body now explicitly puts #1289 first and describes the GPL/AGPL published-fork exception. #1289 is still open, so its merge remains a prerequisite. [D-032 dependency](https://github.com/onemindos/ONEMINDOS/pull/1289)
- `changes/feat-engine-register.md:1` and PR history — All three commits have `Signed-off-by`. The round-two commit ends with the requested Codex co-author line. The previously pushed commits `ac0ba9ef2` and `38b28efae` still lack it. The gate needs a founder disposition for those historical trailers under the no-rewrite rule.

## NITS

- `deploy/engines.yaml:55` and `deploy/engines.yaml:147` — The Go and Node.js entries describe container use. Their pinned binaries also run on the installer host at `deploy/install.sh:911` and `deploy/install.sh:922`. Record the second runtime using the existing `also_runs_as` field and the register's category for pinned host executables.

## Earlier review and gate checks

- `scripts/check-engines.py:137` accepts a modified GPL/AGPL engine with a declared fork, rejects missing and blank fork fields, and still requires an isolated container and protocol. The renamed test at `test/unit/test_engines.py:89` covers isolation independently. `scripts/check-engines.py:50` finds both codename tags and literal repositories with a build-argument tag. The seed scan found Debian, Go, Node.js, NATS and PostgreSQL under `deploy/`.
- `deploy/engines.yaml:102` marks LibreOffice `UNVERIFIED` and keeps the planned container and declared protocol. `deploy/engines.yaml:197` correctly records RAUC v1.15.2 as `LGPL-2.1-or-later` and notes the separate CC0 D-Bus XML. [LibreOffice source header](https://github.com/LibreOffice/core/blob/master/sw/source/core/doc/doc.cxx#L2-L15), [RAUC project licence](https://github.com/rauc/rauc/blob/v1.15.2/README.rst#license), [RAUC D-Bus XML](https://github.com/rauc/rauc/blob/v1.15.2/src/de.pengutronix.rauc.Installer.xml#L2)
- `deploy/engines.yaml:3` documents `used_by` for platform consumers, `deploy/engines.yaml:73` lists the go-pmtiles image, and `deploy/engines.yaml:120` and `deploy/engines.yaml:160` explain the intentionally version-specific JS selectors. The checker documents its JSON-compatible YAML format at `scripts/check-engines.py:157`. The round-one comment-only restic probe now fails as intended. The shell expansion cases above remain open.
- The diff adds one change fragment with `pr: 1301` and hooks the checker into `make lint` at `scripts/lint.sh:26`. No existing tests were changed, weakened or skipped. Protected docs and changelog files are untouched. The PR targets `release/next` and uses `Refs #1293` with no `Closes` reference.
- The diff is limited to the offline checker, register, lint hook, tests and fragment. There are no changes to actuation, the approval queue, authentication, recovery, or the dashboard and its SDK boundary. No secrets, private IPs or local paths were found in the reviewed diff. GitHub hygiene passed.

## What I ran

- `git fetch origin release/next` was denied when the linked checkout tried to write `FETCH_HEAD`. A fetch in a temporary Git repository succeeded and matched the local tracking ref. I reviewed `git diff origin/release/next...HEAD`, ran `git diff --check` successfully, and checked the `Signed-off-by` and co-author trailers. Local `HEAD` matched GitHub's PR head.
- `gh pr checks 1301` ran before any tests. The latest check during review showed `changes`, `dco`, `hygiene` and `merge-gate` passing, `lint` and `unit` pending, and seven other jobs skipped. [GitHub CI run](https://github.com/onemindos/ONEMINDOS/actions/runs/46106560396)
- I attempted the full unit suite through `om-remote` with the Mac slot disabled. The sandbox denied writes to the worker slot cache. I stopped the wait before any suite ran. No full suite or build ran on the Mac.
- `python3 -I -B -m unittest discover -s test/unit -p test_engines.py` passed all 11 tests in 0.036 seconds on the Mac in an isolated copy. Reverting each fix independently gave the expected failure. The old environment selector failed all six cases in `test_requires_active_nonempty_env_pin`. The old GPL rule failed the published-fork acceptance assertion in `test_modified_gpl_needs_a_published_fork`. The old tag filter failed both cases in `test_tag_only_images_are_found_whatever_the_tag`. I restored the checker after each probe. All 11 passed again in 0.038 seconds.
- `python3 -I -B scripts/check-engines.py` validated 21 entries and the deploy images in the isolated copy. Temporary changes to the restic pin and go-pmtiles manifest reproduced the findings above and were restored. No tracked working files changed. No commit, push, merge or GitHub review was made.
