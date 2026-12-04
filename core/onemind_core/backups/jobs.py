# SPDX-License-Identifier: Apache-2.0
"""Signed jobs (contract sdk/contracts/poc-v0.md §12.11; FABRIC.md §5.4).

Two envelope versions:
- `onemind.job/v1`: the backup agent's loopback API on the hub (`AgentClient` below). It names no
  machine, so it is only ever accepted on the box the gateway runs on.
- `onemind.job/v2` (D-029): every job that travels on the bus to a machine (OS update offers,
  image.fetch, a worker's backup.run). It adds `aud` ("node:<id>", the one machine it is for), `kid`
  (which gateway key signed it, `job_kid`) and `policy_epoch` (a machine refuses a job older than the
  newest epoch it has seen). The machine side is internal/backup/job.go `NewNodeJobVerifier`.

The envelope is signed over canonical JSON: `json.dumps(sort_keys=True, separators=(",", ":"),
ensure_ascii=True)`. internal/backup/canonical.go produces the same bytes (a shared test vector
checks it), so the agent verifies exactly what the gateway signed. Floats are refused on both
sides because their text form differs between languages.
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import re
import secrets
import threading
import urllib.error
import urllib.request
from collections.abc import Callable, Iterator
from datetime import datetime, timedelta
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from ..keyfile import create_once
from .settings import BackupsSettings

log = logging.getLogger("onemind.backups")

JOB_SCHEMA = "onemind.job/v1"
JOB_SCHEMA_V2 = "onemind.job/v2"
JOB_TTL = timedelta(minutes=10)
# The first policy epoch: the one a job carries while no stop or revoke has ever changed the answer. The
# signed stop and revoke snapshot (D-029, plan N7) raises it, so a job signed before "Stop" is refused
# after it. Machines already keep the high-water mark.
POLICY_EPOCH = 1
# A node id as the subject tree has it (sdk/schema/onemind.subjects.json placeholder node_id).
_NODE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def _check_no_floats(obj: object, where: str = "params") -> None:
    if isinstance(obj, float):
        raise TypeError(f"{where}: floats are not allowed in signed jobs")
    if isinstance(obj, dict):
        for k, v in obj.items():
            if not isinstance(k, str):
                raise TypeError(f"{where}: keys must be strings")
            _check_no_floats(v, f"{where}.{k}")
    elif isinstance(obj, (list, tuple)):
        for i, v in enumerate(obj):
            _check_no_floats(v, f"{where}[{i}]")


def canonical(obj: object) -> bytes:
    _check_no_floats(obj)
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def _iso(dt: datetime) -> str:
    return dt.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def load_or_create_job_key(path: Path) -> Ed25519PrivateKey:
    """The gateway's job key (PEM PKCS#8, 0600); created with its public half on first use."""
    if path.exists():
        key = serialization.load_pem_private_key(path.read_bytes(), password=None)
        if not isinstance(key, Ed25519PrivateKey):
            raise ValueError(f"{path.name} is not an Ed25519 key")
        return key
    path.parent.mkdir(parents=True, exist_ok=True)
    key = Ed25519PrivateKey.generate()
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    if not create_once(path, pem):  # another start created it first: use theirs
        return load_or_create_job_key(path)
    pub = path.with_suffix(".pub")
    pub.unlink(missing_ok=True)  # a public half without its key (an earlier start cut short)
    create_once(pub, public_pem(key), 0o644)
    pub.chmod(0o644)
    log.info("created the backup job key and %s", pub.name)
    return key


def public_pem(key: Ed25519PrivateKey) -> bytes:
    return key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)


def job_kid(pub: Ed25519PublicKey) -> str:
    """The key id of a job public key: "job-" + the first 16 hex digits of sha256(raw 32-byte key).

    Derived from the key itself, so a machine computes it from the key it pinned at join and needs no
    separate list. internal/backup/job.go `JobKeyID` makes the same string (shared test vector)."""
    raw = pub.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return "job-" + hashlib.sha256(raw).hexdigest()[:16]


def job_kid_pem(pem: str | bytes) -> str:
    """`job_kid` of a PEM public key (what the join reply sends beside `job_pubkey`)."""
    pub = serialization.load_pem_public_key(pem.encode() if isinstance(pem, str) else pem)
    if not isinstance(pub, Ed25519PublicKey):
        raise ValueError("the job key is not an Ed25519 key")
    return job_kid(pub)


def gateway_job_key_path(gw_settings) -> Path:
    """The gateway's one job key file: ONEMIND_BACKUPS_JOB_KEY_FILE, else <audit dir>/custodian/job.key.

    Backups, rollouts, image.fetch and the fabric join reply all use this file, so a machine pins one
    key (job.pub) for every job the gateway signs."""
    cfg = gw_settings.section(BackupsSettings)
    return Path(cfg.job_key_file or (gw_settings.audit_path.parent / "custodian" / "job.key"))


def lazy_job_key(path: Path) -> Callable[[], Ed25519PrivateKey]:
    """A loader that reads (or creates) the job key on first call and keeps it; a failed read is retried."""
    lock = threading.Lock()
    held: list[Ed25519PrivateKey] = []

    def get() -> Ed25519PrivateKey:
        with lock:
            if not held:
                held.append(load_or_create_job_key(path))
            return held[0]

    return get


def sign_job(
    key: Ed25519PrivateKey, kind: str, params: dict, now: datetime, *, action_id: str | None = None,
    ttl: timedelta = JOB_TTL, job_id: str | None = None,
) -> dict:
    """A v1 envelope: only for the backup agent on the gateway's own box (loopback). Never for a machine."""
    env = _envelope(JOB_SCHEMA, kind, params, now, action_id, ttl, job_id)
    env["sig"] = base64.b64encode(key.sign(canonical(env))).decode("ascii")
    return env


def sign_job_v2(
    key: Ed25519PrivateKey, kind: str, params: dict, now: datetime, *, node_id: str, policy_epoch: int = POLICY_EPOCH,
    action_id: str | None = None, ttl: timedelta = JOB_TTL, job_id: str | None = None,
) -> dict:
    """A v2 envelope for one machine: `aud` = "node:<node_id>", the signing key's `kid`, the policy epoch."""
    if not isinstance(node_id, str) or not _NODE_ID_RE.fullmatch(node_id):
        raise ValueError("node_id must be a node id (letters, digits, - and _, at most 64)")
    if isinstance(policy_epoch, bool) or not isinstance(policy_epoch, int) or policy_epoch < 0:
        raise ValueError("policy_epoch must be a non-negative integer")
    env = _envelope(JOB_SCHEMA_V2, kind, params, now, action_id, ttl, job_id)
    env.update({"aud": f"node:{node_id}", "kid": job_kid(key.public_key()), "policy_epoch": policy_epoch})
    env["sig"] = base64.b64encode(key.sign(canonical(env))).decode("ascii")
    return env


def _envelope(schema: str, kind: str, params: dict, now: datetime, action_id: str | None, ttl: timedelta,
              job_id: str | None) -> dict:
    return {
        "schema": schema,
        "job_id": job_id or "job_" + secrets.token_hex(13),
        "action_id": action_id,
        "kind": kind,
        "params": params,
        "params_sha256": "sha256:" + hashlib.sha256(canonical(params)).hexdigest(),
        "issued_at": _iso(now),
        "expires_at": _iso(now + ttl),
    }


class AgentError(Exception):
    """The agent could not be reached, refused the envelope, or the job failed."""

    def __init__(self, kind: str, message: str, *, reason: str, result: object = None):
        super().__init__(message)
        self.kind = kind
        self.reason = reason  # agent_unreachable | refused:<code> | failed
        self.result = result


class AgentClient:
    """Posts signed jobs to the agent's loopback API (`POST /api/v1/backup/jobs`)."""

    def __init__(self, url: str, key: Ed25519PrivateKey, clock: Callable[[], datetime], timeout_s: float):
        self.url = url.rstrip("/") + "/api/v1/backup/jobs"
        self.key = key
        self.clock = clock
        self.timeout_s = timeout_s

    def _post(self, kind: str, params: dict, action_id: str | None, timeout: float | None):
        body = json.dumps(sign_job(self.key, kind, params, self.clock(), action_id=action_id)).encode()
        req = urllib.request.Request(self.url, data=body, method="POST", headers={"Content-Type": "application/json"})
        try:
            return urllib.request.urlopen(req, timeout=timeout or self.timeout_s)  # noqa: S310 (loopback URL, validated)
        except urllib.error.HTTPError as e:
            try:
                detail = json.loads(e.read() or b"{}")
            except ValueError:
                detail = {}
            code = detail.get("error", str(e.code))
            raise AgentError(kind, f"the backup agent refused the job: {detail.get('detail', e.reason)}",
                             reason=f"refused:{code}") from None
        except (urllib.error.URLError, OSError) as e:
            raise AgentError(kind, f"the backup agent is not reachable ({e.__class__.__name__})",
                             reason="agent_unreachable") from None

    def job(self, kind: str, params: dict, *, action_id: str | None = None, timeout: float | None = None) -> object:
        with self._post(kind, params, action_id, timeout) as resp:
            out = json.loads(resp.read() or b"{}")
        if out.get("state") != "succeeded":
            raise AgentError(kind, out.get("error") or "the job failed", reason="failed", result=out.get("result"))
        return out.get("result")

    def file(self, params: dict, chunk: int = 1 << 16) -> tuple[Iterator[bytes], dict]:
        """Stream one file out of a snapshot. A body shorter than Content-Length raises."""
        resp = self._post("backup.file", params, None, None)
        if resp.headers.get("OneMind-Job-State") != "succeeded":
            with resp:
                out = json.loads(resp.read() or b"{}")
            raise AgentError("backup.file", out.get("error") or "the file could not be read", reason="failed")
        headers = {"Content-Length": resp.headers.get("Content-Length", "0"),
                   "name": resp.headers.get("OneMind-File-Name", "file")}

        def gen() -> Iterator[bytes]:
            with resp:
                while True:
                    b = resp.read(chunk)
                    if not b:
                        return
                    yield b

        return gen(), headers
