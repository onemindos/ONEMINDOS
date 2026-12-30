# SPDX-License-Identifier: Apache-2.0
"""deploy/install.sh secrets_encryption_check: every Secret ends up stored encrypted (H-12, #2398).

k3s updates its own node-password Secret around node registration, so the installer's rewrite of
existing Secrets can meet "Conflict" (e2e golden-path, PR #2383). The functions run here against a
stub k3s and a real SQLite file with kine's table, the datastore the installer checks: the stub's
replace answers Conflict as told and otherwise stores a new row, encrypted unless told not to.
"""
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
INSTALL = (ROOT / "deploy/install.sh").read_text()


def func(name):
    return re.search(rf"^{name}\(\) \{{\n.*?^\}}\n", INSTALL, re.S | re.M).group(0)


FUNCS = "".join(func(n) for n in ("secrets_encryption_check", "secret_rewrite", "secrets_unencrypted"))
NODE_PW = "kube-system/onemind-hub.node-password.k3s"
SECRETS = [NODE_PW, "onemind/gateway-db", "onemind/nats-creds"]
PLAIN = b"k8s\x00\n\x0c\n\x02v1\x12\x06Secret"  # how the API server stores an object with no encryption
ENC = b"k8s:enc:aescbc:v1:aescbckey:\x8a\x11"

STUB = r"""#!/bin/sh
# Stub k3s. STUB_CONFLICT="ns/name:N": the first N replaces of that Secret answer Conflict, as when
# k3s updated it between our get and replace. STUB_PLAIN="ns/name": its replace stores it in clear.
# STUB_GONE="ns/name": listed, but deleted before it is read again.
echo "$*" >> "$STUB_LOG"
case "$*" in
  "secrets-encrypt status") echo "Encryption Status: Enabled"; exit 0 ;;
  "kubectl get secrets -A -o jsonpath="*) printf '%s\n' $STUB_SECRETS; exit 0 ;;
  "kubectl -n "*" get secret "*)
    ns=$3; name=$6
    if [ "$ns/$name" = "$STUB_GONE" ]; then
      echo "Error from server (NotFound): secrets \"$name\" not found" >&2; exit 1
    fi
    printf '{"kind":"Secret","metadata":{"name":"%s","namespace":"%s"}}\n' "$name" "$ns"; exit 0 ;;
  "kubectl replace -f -")
    key=$(sed -n 's/.*"name":"\([^"]*\)","namespace":"\([^"]*\)".*/\2\/\1/p')
    echo "replace $key" >> "$STUB_LOG"
    n=$(grep -cx "replace $key" "$STUB_LOG")
    case "$STUB_CONFLICT" in "$key":*)
      if [ "$n" -le "${STUB_CONFLICT##*:}" ]; then
        echo "Error from server (Conflict): error when replacing \"STDIN\": Operation cannot be fulfilled on secrets \"${key#*/}\": the object has been modified; please apply your changes to the latest version and try again" >&2
        exit 1
      fi ;;
    esac
    v="k8s:enc:aescbc:v1:aescbckey:x"; [ "$key" = "$STUB_PLAIN" ] && v="k8s-plain"
    sqlite3 "$K3S_DB" "INSERT INTO kine(name, deleted, value) VALUES('/registry/secrets/$key', 0, CAST('$v' AS BLOB));" || exit 1
    exit 0 ;;
esac
echo "stub k3s: unexpected call: $*" >&2
exit 2
"""


def make_db(path, rows):
    db = sqlite3.connect(path)
    # kine's table (k3s-io/kine pkg/drivers/sqlite); every write adds a row, the newest id per name is current.
    db.execute("CREATE TABLE kine (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, created INTEGER, deleted INTEGER,"
               " create_revision INTEGER, prev_revision INTEGER, lease INTEGER, value BLOB, old_value BLOB)")
    db.executemany("INSERT INTO kine(name, deleted, value) VALUES(?, ?, ?)", rows)
    db.commit()
    db.close()


@unittest.skipUnless(shutil.which("bash") and shutil.which("sqlite3"), "bash and sqlite3 run the installer functions")
class SecretsEncryption(unittest.TestCase):
    def run_check(self, rows=None, marker=False, secrets=SECRETS, **stub):
        with tempfile.TemporaryDirectory() as tmp:
            k3s = Path(tmp, "k3s")
            k3s.write_text(STUB)
            k3s.chmod(0o755)
            log = Path(tmp, "calls.log")
            log.touch()
            db = Path(tmp, "state.db")
            if rows is None:  # an install from before encryption: everything in clear
                rows = [(f"/registry/secrets/{s}", 0, PLAIN) for s in SECRETS]
                rows += [("/registry/secrets/default/old", 0, PLAIN), ("/registry/secrets/default/old", 1, b""),
                         ("/registry/configmaps/default/x", 0, PLAIN)]
            if rows != "missing":
                make_db(db, rows)
            etc = Path(tmp, "etc")
            etc.mkdir()
            if marker:
                Path(etc, "k3s-secrets-reencrypted").touch()
            script = ("set -euo pipefail\n"
                      "log() { printf '==> %s\\n' \"$*\"; }\n"
                      "warn() { printf 'WARNING: %s\\n' \"$*\" >&2; }\n"
                      "die() { printf 'ERROR: %s\\n' \"$*\" >&2; exit 1; }\n"
                      "sleep() { :; }\n"
                      f"{FUNCS}secrets_encryption_check\n")
            env = dict(os.environ, BIN=tmp, ETC=str(etc), K3S_DB=str(db), STUB_LOG=str(log),
                       STUB_SECRETS=" ".join(secrets), STUB_CONFLICT=stub.get("conflict", ""),
                       STUB_PLAIN=stub.get("plain", ""), STUB_GONE=stub.get("gone", ""))
            r = subprocess.run(["bash", "-c", script], env=env, capture_output=True, text=True, timeout=60)
            current = {}
            if rows != "missing":
                c = sqlite3.connect(db)
                for name, deleted, value in c.execute("SELECT name, deleted, value FROM kine ORDER BY id"):
                    current[name] = (deleted, bytes(value))
                c.close()
            return r, log.read_text(), current, Path(etc, "k3s-secrets-reencrypted").exists()

    def assert_all_encrypted(self, current):
        for s in SECRETS:
            self.assertTrue(current[f"/registry/secrets/{s}"][1].startswith(b"k8s:enc:"), s)

    def test_conflict_on_the_node_password_is_retried_for_that_secret_and_all_end_encrypted(self):
        # The race from #2398: k3s rewrites its node-password Secret while we replace our copy.
        r, calls, current, marker = self.run_check(conflict=f"{NODE_PW}:2")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(calls.count(f"replace {NODE_PW}"), 3)  # two Conflicts, then stored
        self.assertEqual(calls.count("kubectl -n kube-system get secret onemind-hub.node-password.k3s -o json"), 3)
        for s in SECRETS[1:]:
            self.assertEqual(calls.count(f"replace {s}"), 1, s)  # the others are not rewritten again
        self.assert_all_encrypted(current)
        self.assertTrue(marker)
        self.assertNotIn("Conflict", r.stderr)

    def test_a_conflict_that_never_clears_fails_the_install_and_names_the_secret(self):
        r, calls, current, marker = self.run_check(conflict=f"{NODE_PW}:99")
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(calls.count(f"replace {NODE_PW}"), 6)  # bounded
        self.assertIn(f"rewriting Secret {NODE_PW} so it is stored encrypted failed", r.stderr)
        self.assertIn("Conflict", r.stderr)
        self.assertFalse(marker)

    def test_a_secret_left_in_clear_fails_the_install(self):
        r, _, current, marker = self.run_check(plain="onemind/nats-creds")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Secrets still stored in clear in the k3s datastore: onemind/nats-creds", r.stderr)
        self.assertFalse(marker)

    def test_a_later_run_rewrites_only_secrets_still_in_clear_then_verifies(self):
        rows = [(f"/registry/secrets/{s}", 0, ENC) for s in SECRETS[:2]] + [(f"/registry/secrets/{SECRETS[2]}", 0, PLAIN)]
        r, calls, current, marker = self.run_check(rows=rows, marker=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(re.findall(r"^replace (\S+)$", calls, re.M), [SECRETS[2]])
        self.assert_all_encrypted(current)

    def test_a_later_run_with_everything_encrypted_writes_nothing(self):
        rows = [(f"/registry/secrets/{s}", 0, ENC) for s in SECRETS]
        r, calls, _, marker = self.run_check(rows=rows, marker=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("replace", calls)
        self.assertNotIn("rewriting", r.stdout)

    def test_a_later_run_that_finds_a_secret_in_clear_and_cannot_fix_it_fails(self):
        rows = [(f"/registry/secrets/{s}", 0, ENC) for s in SECRETS[:2]] + [(f"/registry/secrets/{SECRETS[2]}", 0, PLAIN)]
        r, _, _, _ = self.run_check(rows=rows, marker=True, plain=SECRETS[2])
        self.assertNotEqual(r.returncode, 0)
        self.assertIn(f"Secrets still stored in clear in the k3s datastore: {SECRETS[2]}", r.stderr)

    def test_a_secret_deleted_before_its_rewrite_is_done(self):
        # Listed by the API, gone when read again: it is no longer stored, so there is nothing to encrypt.
        rows = [(f"/registry/secrets/{s}", 0, PLAIN) for s in SECRETS] + [(f"/registry/secrets/{NODE_PW}", 1, b"")]
        r, calls, current, marker = self.run_check(rows=rows, gone=NODE_PW)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn(f"replace {NODE_PW}", calls)
        self.assertTrue(current[f"/registry/secrets/{SECRETS[1]}"][1].startswith(b"k8s:enc:"))
        self.assertTrue(marker)

    def test_an_unreadable_datastore_fails_rather_than_passing(self):
        r, calls, _, _ = self.run_check(rows="missing", marker=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("cannot read the k3s datastore", r.stderr)
        self.assertNotIn("replace", calls)

    def test_a_datastore_with_no_secret_rows_fails_rather_than_passing(self):
        r, _, _, _ = self.run_check(rows=[("/registry/configmaps/default/x", 0, PLAIN)], marker=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("cannot read the k3s datastore", r.stderr)

    def test_the_datastore_path_is_the_k3s_default(self):
        self.assertIn("\nK3S_DB=/var/lib/rancher/k3s/server/db/state.db", INSTALL)
        self.assertIn("secrets_encryption_check\n}", INSTALL)  # still run at the end of k3s_server


if __name__ == "__main__":
    unittest.main()
