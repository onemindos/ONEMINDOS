# SPDX-License-Identifier: Apache-2.0
"""Owner-only Vault entries reuse the encrypted app-secrets store, without workload materialization."""

import json
from hashlib import sha256
from threading import Lock
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from ...actions import FeatureAction
from ...appsecrets.api import SealedInput
from ...appsecrets.crypto import SealedInputError, VAULT_NAMESPACE, sealed_context
from ...appsecrets.service import DEFAULT_TTL, value_problem
from ...appsecrets.spec import KeyDecl
from ...appsecrets.store import NewValue, StagedValue
from ...auth import Principal
from ...errors import ApiError
from ...executors import ExecResult
from ...ledger import TERMINAL, same_requester

TYPE = "vault.credential.set"
KEY = "value"
Name = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_-]{0,63}$")]
DECLARATION = KeyDecl(KEY, "password", "", True, False)


class CredentialChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Name
    expected_version: int = Field(ge=0, le=2_147_483_646, strict=True,
                                  description="0 adds an entry; a positive value rotates that stored version.")
    sealed: SealedInput


class Vault:
    def __init__(self, gw, secrets):
        self.gw = gw
        self.secrets = secrets
        self.repo = secrets.repo
        self.lock = Lock()

    def action(self) -> FeatureAction:
        return FeatureAction("sensitive", self.apply, requesters=frozenset(), check=self.check, release=self.release)

    def request(self, p: Principal, change: CredentialChange, key: str) -> tuple[dict, bool]:
        if not p.is_owner:
            raise ApiError(403, "permission_denied", "Only an owner may change Vault credentials")
        # The sealed input is bound to the box and the credential slug.
        try:
            form = json.loads(self.secrets.key.open_sealed(
                change.sealed.model_dump(exclude_none=True), sealed_context(f"{VAULT_NAMESPACE}/{change.name}")))
            value = form["values"]["credential"][KEY]
        except (SealedInputError, ValueError, KeyError, TypeError):
            raise ApiError(422, "conflict", "The sealed form could not be read for this credential", reason="bad_sealed") from None
        if problem := value_problem(DECLARATION, value):
            raise ApiError(422, "conflict", f"Credential {problem}", reason="bad_credential")
        fingerprint = self.secrets.key.fingerprint(VAULT_NAMESPACE, change.name, value)
        params = {"name": change.name, "expected_version": change.expected_version, "fingerprint": fingerprint}
        ledger_key = "vault:" + sha256(f"{p.id}\0{key}".encode()).hexdigest()
        now = self.gw.clock()
        with self.lock:
            existing = self.gw.actions.repo.get_by_idempotency_key(ledger_key)
            if existing is None and not self.still_current(params):
                raise ApiError(409, "stale_precondition", "The credential changed; reload Vault and try again")
            action, created = self.gw.actions.request_feature(p, TYPE, params, idempotency_key=ledger_key,
                                                              expires_at=now + DEFAULT_TTL)
            if action["type"] != TYPE or action["params"] != params or not same_requester(action["requested_by"], p):
                raise ApiError(409, "conflict", "Idempotency-Key was used for a different Vault request")
            if action["state"] == "awaiting_approval" and not self.repo.staged(action["id"]):
                # Store the ciphertext for the final version, so approving never opens a value.
                aad = f"onemind/vault/v1\0{change.name}\0{change.expected_version + 1}".encode()
                nonce, ciphertext = self.secrets.key.encrypt(value.encode("utf-8"), aad)
                staged = StagedValue(change.name, KEY, "set", ciphertext, nonce, self.secrets.key.key_id, fingerprint)
                self.repo.stage(action["id"], VAULT_NAMESPACE, [staged], p.id, now)
                # A concurrent deny or expiry may have occurred before staging completed.
                self.discard_decided(action["id"])
            return action, created

    def still_current(self, params: dict) -> bool:
        return self.repo.version(VAULT_NAMESPACE, params["name"], KEY) == params["expected_version"]

    def staged_value(self, action):
        rows = self.repo.staged(action.id)
        if len(rows) != 1:
            return None
        row = rows[0]
        expected = (action.params["name"], KEY, action.params["fingerprint"], self.secrets.key.key_id, "set")
        if (row.name, row.key, row.fingerprint, row.key_id, row.op) != expected:
            return None
        return row if row.ciphertext and row.nonce else None

    def check(self, action) -> str | None:
        if not self.still_current(action.params):
            return "The credential changed; reload Vault and file a fresh request"
        if self.staged_value(action) is None:
            return "The staged credential is unavailable; submit the sealed form again"
        return None

    def release(self, action) -> None:
        self.discard_decided(action.id)

    def discard_decided(self, action_id: str) -> None:
        saved = self.gw.actions.repo.get(action_id)
        if saved is not None and saved.state in TERMINAL:
            self.secrets.discard(action_id)

    def apply(self, action, finish) -> None:
        with self.lock:
            row = self.staged_value(action)
            approved = self.gw.actions.repo.get(action.id)
            approver = approved.decided_by if approved else None
            if row is None or not approver or approver.get("kind") != "person" or approver.get("role") != "owner":
                finish(ExecResult("failed", "The staged credential or owner approval is unavailable"))
                return
            expected = action.params["expected_version"]
            value = NewValue(row.name, KEY, row.ciphertext, row.nonce, row.key_id, expected + 1, "owner", row.fingerprint)
            if not self.repo.compare_and_commit(VAULT_NAMESPACE, value, expected, action.id, approver["id"], self.gw.clock()):
                finish(ExecResult("failed", "The credential version changed; file a fresh request"))
                return
            self.gw.events.publish_event("vault", "rotated" if expected else "created", {"version": value.version},
                                         principal=approver, action_id=action.id)
            finish(ExecResult("succeeded", "Vault credential saved"))
