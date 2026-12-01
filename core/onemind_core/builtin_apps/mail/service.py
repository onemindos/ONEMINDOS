# SPDX-License-Identifier: Apache-2.0
"""Private mail accounts, approved outbound changes, and D0 inbox copies."""

import imaplib
import json
import smtplib
from datetime import timedelta
from hashlib import sha256
from uuid import NAMESPACE_URL, UUID, uuid5

from cryptography.exceptions import InvalidTag
from pydantic import ValidationError

from ...actions import FeatureAction
from ...appsecrets.crypto import SealedInputError, b64u, sealed_context, unb64u
from ...appsecrets.store import NewValue
from ...auth import Principal
from ...errors import ApiError
from ...executors import ExecResult
from ...ledger import TERMINAL
from ..records import CreateRecordRequest, RecordInput, RecordUpdate, UpdateRecordRequest, atomic_write
from . import transport
from .models import Account, AccountPublic, AccountSummary, MailPreview, MailSync, SendRequest, SetupRequest, ShareRequest

SETUP = "mail.setup"
SEND = "mail.send"
SHARE = "mail.share"


def absent() -> ApiError:
    return ApiError(404, "not_found", "no such Mail account or request")


class Mail:
    def __init__(self, builtin, vault):
        self.builtin = builtin
        self.records = builtin.records
        self.gw = builtin.gw
        self.entry = builtin.registry["mail"]
        self.vault = vault
        self.key = vault.key
        self.staging = self.gw.settings.audit_path.parent / "mail-proposals"

    def namespace(self, owner: str) -> str:
        # The colon reserves this namespace for the gateway, outside Market app IDs.
        return "mail:" + sha256(owner.encode()).hexdigest()[:48]

    def _aad(self, owner: str, id: str, version: int) -> bytes:
        return f"onemind/mail/account/v1/{self.namespace(owner)}/{id}/{version}".encode()

    def _open_account(self, owner, row) -> Account:
        try:
            return Account.model_validate_json(self.key.decrypt(row.nonce, row.ciphertext, self._aad(owner, row.name, row.version)))
        except (InvalidTag, ValidationError):
            raise ApiError(409, "stale_precondition", "the Vault cannot open these credentials") from None

    def accounts(self, owner: str) -> list[AccountSummary]:
        return [AccountSummary(account_id=name, **self._open_account(owner, row).model_dump(exclude={"password"}))
                for (name, key), row in self.vault.repo.current(self.namespace(owner)).items() if key == "connection"]

    def get(self, owner: str, id: UUID):
        row = self.vault.repo.current(self.namespace(owner)).get((str(id), "connection"))
        if row is None:
            raise absent()
        return self._open_account(owner, row), row.version

    def sync(self, p: Principal, id: UUID) -> MailSync:
        account, _ = self.get(p.id, id)
        imported = skipped = 0
        try:
            for validity, uid, raw in transport.receive(account):
                if raw is None:
                    skipped += 1
                    continue
                # The same IMAP UID identifies the same immutable message within one UIDVALIDITY epoch.
                source = f"{account.imap_host}/{id}/{validity.decode()}/{uid.decode()}"
                record_id = uuid5(NAMESPACE_URL, json.dumps([self.entry.id, p.id, source]))
                path = self.records.app_dir(self.entry) / "originals" / f"{record_id}.eml"
                if not path.exists():
                    atomic_write(path, raw)
                title, body = transport.projection(raw)
                _, created = self.records.change(self.entry, p, CreateRecordRequest(
                    change="create", record=RecordInput(kind="message", title=title, body=body)), source)
                imported += int(created)
        except (OSError, imaplib.IMAP4.error):
            raise ApiError(503, "unavailable", "could not sync the mailbox; local copies are still available") from None
        return MailSync(imported=imported, skipped_large=skipped)

    def _file(self, params):
        return self.staging / (params["reference"] + "." + params["fingerprint"])

    def _open(self, params) -> bytes:
        try:
            value = unb64u(self._file(params).read_text(encoding="ascii"))
            return self.key.decrypt(value[:12], value[12:], f"{params['reference']}/{params['fingerprint']}".encode())
        except (FileNotFoundError, InvalidTag, SealedInputError):
            raise ApiError(409, "stale_precondition", "the Mail proposal is unavailable") from None

    def request(self, owner: Principal, req: SetupRequest | SendRequest | ShareRequest, key: str):
        if req.change == "setup":
            id = uuid5(NAMESPACE_URL, self.key.fingerprint("mail account", owner.id, req.account.address))
            try:
                source = json.loads(self.key.open_sealed(req.sealed.model_dump(), sealed_context("mail")))
                plaintext = Account(**req.account.model_dump(), password=source["values"]["mail"]["password"]).model_dump_json()
            except (SealedInputError, ValidationError, KeyError, ValueError, TypeError):
                raise ApiError(422, "conflict", "the sealed Mail password is invalid") from None
            action_type = SETUP
        elif req.change == "share":
            id = req.record_id
            plaintext = req.model_dump_json()
            action_type = SHARE
        else:
            id = req.account_id
            plaintext = req.model_dump_json()
            action_type = SEND
        reference = sha256(f"{owner.id}\x00{key}".encode()).hexdigest()
        ledger_key = "mail:" + reference
        digest = self.key.fingerprint("mail", reference, plaintext)
        with self.records.locked(self.entry):
            existing = self.gw.actions.repo.get_by_idempotency_key(ledger_key)
            params = {"reference": reference, "fingerprint": digest, "subject": str(id), "app_id": "mail"}
            if existing is not None:
                # Replays after a rotation use the original approved version.
                params["version"] = existing.params["version"]
            else:
                if action_type == SHARE:
                    current = self.records.current(self.entry, id, owner)
                    if current.author != owner.id or current.version != req.version:
                        raise ApiError(409, "stale_precondition", "the message changed; request sharing again")
                    params["version"] = current.version
                else:
                    row = self.vault.repo.current(self.namespace(owner.id)).get((str(id), "connection"))
                    if row is None and action_type == SEND:
                        raise absent()
                    params["version"] = row.version if row else 0
                nonce, encrypted = self.key.encrypt(plaintext.encode(), f"{reference}/{digest}".encode())
                atomic_write(self._file(params), b64u(nonce + encrypted))
            try:
                return self.gw.actions.request_feature(owner, action_type, params, idempotency_key=ledger_key,
                                                       expires_at=self.gw.clock() + timedelta(hours=24), pending_cap=True)
            finally:
                if existing is None and self.gw.actions.repo.get_by_idempotency_key(ledger_key) is None:
                    self._file(params).unlink(missing_ok=True)

    def preview(self, owner: Principal, action_id: str) -> MailPreview:
        action = self.gw.actions.get(action_id)
        if action["type"] not in (SETUP, SEND, SHARE) or action["requested_by"]["id"] != owner.id:
            raise absent()
        params = action["params"]
        contents = self._open(params)
        if action["type"] == SETUP:
            return MailPreview(change="setup", account=AccountPublic.model_validate_json(contents))
        if action["type"] == SHARE:
            share = ShareRequest.model_validate_json(contents)
            record = self.records.current(self.entry, share.record_id, owner)
            return MailPreview(change="share", share=share, title=record.title)
        account, version = self.get(owner.id, UUID(params["subject"]))
        if version != params["version"]:
            raise ApiError(409, "stale_precondition", "the account changed; request the send again")
        return MailPreview(change="send", account=account, message=SendRequest.model_validate_json(contents))

    def run(self, action, finish) -> None:
        owner = action.requested_by["id"]
        approved = self.gw.actions.repo.get(action.id).decided_by
        if not approved or approved != {"id": owner, "role": "owner", "kind": "person"} or "mail" in self.gw.disabled_apps():
            finish(ExecResult("failed", "the account owner must approve while Mail is enabled"))
            return
        params = action.params
        id = params["subject"]
        try:
            data = self._open(params)
            if action.type == SETUP:
                version = params["version"] + 1
                with self.records.locked(self.entry):
                    old = self.vault.repo.current(self.namespace(owner)).get((id, "connection"))
                    if (old.version if old else 0) != params["version"]:
                        raise ApiError(409, "stale_precondition", "the account changed; request setup again")
                    nonce, ciphertext = self.key.encrypt(data, self._aad(owner, id, version))
                    new = NewValue(id, "connection", ciphertext, nonce, self.key.key_id, version, "owner", params["fingerprint"])
                    self.vault.repo.commit(self.namespace(owner), [new], [], action.id, owner, self.gw.clock())
                outcome = "account_updated"
            elif action.type == SHARE:
                principal = Principal(**approved)
                share = ShareRequest.model_validate_json(data)
                record = self.records.current(self.entry, share.record_id, principal)
                agents = set(record.shared_agents)
                if share.allow:
                    agents.add(share.agent_id)
                else:
                    agents.discard(share.agent_id)
                fields = record.model_dump(include=set(RecordInput.model_fields) - {"shared_agents"})
                if len(agents) > 20:
                    raise ApiError(409, "conflict", "the message already shares with twenty agents")
                update = RecordUpdate(**fields, version=share.version, shared_agents=sorted(agents))
                self.records.change(self.entry, principal, UpdateRecordRequest(change="update", record_id=record.id, record=update))
                finish(ExecResult("succeeded", "Mail access updated"))
                return
            else:
                account, version = self.get(owner, UUID(id))
                if version != params["version"]:
                    raise ApiError(409, "stale_precondition", "the account changed; request the send again")
                transport.submit(account, SendRequest.model_validate_json(data), action.id, self.gw.clock())
                outcome = "sent"
        except ApiError as exc:
            finish(ExecResult("failed", exc.message))
            return
        except transport.UnconfirmedSubmission:
            finish(ExecResult("outcome_unknown", "the mail provider could not confirm delivery; check before resending"))
            return
        except (OSError, smtplib.SMTPException):
            finish(ExecResult("failed", "the mail provider was unavailable or refused submission"))
            return
        self.gw.events.publish_event("mail", outcome, {"account_id": id}, action_id=action.id, principal=approved)
        finish(ExecResult("succeeded", "Mail account saved" if action.type == SETUP else "Mail accepted by the submission server"))

    def release(self, action) -> None:
        saved = self.gw.actions.repo.get(action.id)
        if saved and saved.state in TERMINAL:
            self._file(action.params).unlink(missing_ok=True)

    def register_actions(self) -> None:
        self.gw.actions.register_type(SETUP, FeatureAction("sensitive", self.run, owner_passkey=True, release=self.release))
        self.gw.actions.register_type(SHARE, FeatureAction("sensitive", self.run, owner_passkey=True, release=self.release))
        self.gw.actions.register_type(SEND, FeatureAction("sensitive", self.run, release=self.release, background=True))
