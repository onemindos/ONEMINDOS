# SPDX-License-Identifier: Apache-2.0
"""Passwords into the Vault from a password manager's CSV export: one owner request, approved like any change.

The export is sealed on the device to the box key in chunks (`/v1/secrets/public-key`), opened only here, read
in memory and never written to a file. The opened buffer is overwritten once read. What the request stores and
audits is the count, the entry names and a keyed fingerprint; every password stays encrypted until approval.

Formats are told apart by their header row, never guessed from the rows: Chrome, Edge and Google Password
Manager (`name,url,username,password,note`), Apple Passwords and Safari (`Title,URL,Username,Password,Notes,
OTPAuth`), Bitwarden (`folder,favorite,type,name,notes,fields,reprompt,login_uri,login_username,login_password,
login_totp`) and 1Password (`Title,Url,Username,Password,OTPAuth,Favorite,Archived,Tags,Notes`).
"""

from __future__ import annotations

import csv
import io
import json
import re
from dataclasses import dataclass
from hashlib import sha256
from threading import Lock
from urllib.parse import urlsplit

from ...actions import FeatureAction
from ...appsecrets.crypto import SealedInputError, VAULT_NAMESPACE, sealed_context
from ...appsecrets.service import DEFAULT_TTL, value_problem
from ...appsecrets.store import NewValue, StagedValue
from ...auth import Principal
from ...errors import ApiError
from ...executors import ExecResult
from ...ledger import TERMINAL, same_requester
from .service import DECLARATION, KEY

TYPE = "vault.import"
MAX_ENTRIES = 2000
ALIASES = {
    "title": ("name", "title"),
    "url": ("url", "login_uri", "website"),
    "username": ("username", "login_username"),
    "password": ("password", "login_password"),
    "notes": ("note", "notes"),
    "otp": ("otpauth", "login_totp"),
    "type": ("type",),
}


@dataclass
class Login:
    name: str
    site: str
    value: str | None  # the one-line JSON stored in the Vault; None when the row cannot come over
    problem: str | None = None


def import_context(index: int) -> str:
    return sealed_context(f"{VAULT_NAMESPACE}/import/{index}")


def detect(header: list[str]) -> tuple[str, dict[str, int]]:
    cols = [h.strip().lstrip("﻿").lower() for h in header]
    where = {field: next((cols.index(a) for a in names if a in cols), -1) for field, names in ALIASES.items()}
    if where["password"] < 0:
        raise ApiError(422, "conflict", "This file has no password column. Export a CSV from Chrome, Apple "
                       "Passwords, Bitwarden or 1Password.", reason="unknown_format")
    if "login_uri" in cols:
        kind = "bitwarden"
    elif "archived" in cols or "tags" in cols:
        kind = "1password"
    elif "otpauth" in cols:
        kind = "apple"
    else:
        kind = "chrome"
    return kind, where


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def read_export(buf: bytearray) -> tuple[str, list[dict[str, str]]]:
    """Rows of the export as {field: text}. Overwrites `buf` before returning, whatever happens."""
    try:
        text = bytes(buf).decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ApiError(422, "conflict", "The export is not UTF-8 text", reason="unknown_format") from None
    finally:
        buf[:] = bytes(len(buf))
    rows = csv.reader(io.StringIO(text, newline=""))
    header = next(rows, None)
    if not header:
        raise ApiError(422, "conflict", "The export is empty", reason="empty_file")
    kind, where = detect(header)
    out = []
    for row in rows:
        if not any(cell.strip() for cell in row):
            continue
        if len(out) >= MAX_ENTRIES:
            raise ApiError(413, "too_large", f"An import holds at most {MAX_ENTRIES} entries; split the export")
        out.append({f: (row[i] if 0 <= i < len(row) else "") for f, i in where.items()})
    return kind, out


def logins(rows: list[dict[str, str]], taken: set[str]) -> list[Login]:
    """Each row as a Vault entry with a unique name, or with the reason it stays in the source."""
    used = set(taken)
    out = []
    for row in rows:
        site = urlsplit(row["url"].strip()).hostname or row["title"].strip() or "unnamed"
        base = _slug(f"{site}-{row['username'].strip()}") or "login"
        base = (base if base[0].isalpha() else f"login-{base}")[:58].rstrip("-")
        name, n = base, 2
        while name in used:
            name, n = f"{base}-{n}", n + 1
        login = Login(name, site[:200], None)
        out.append(login)
        if row["type"].strip().lower() not in ("", "login"):
            login.problem = "Not a login (a card, note or identity); it stays in the source"
            continue
        if not row["password"]:
            login.problem = "This entry has no password (for example a passkey); it stays in the source"
            continue
        value = json.dumps({"schema": "onemind.vault-login/v1", "url": row["url"].strip(),
                            "username": row["username"].strip(), "password": row["password"],
                            "otp": row["otp"].strip(), "notes": row["notes"]},
                           ensure_ascii=False, separators=(",", ":"))
        if problem := value_problem(DECLARATION, value):
            login.problem = f"Cannot be stored in the Vault: the entry {problem}"
            continue
        used.add(name)
        login.value = value
    return out


class VaultImport:
    def __init__(self, gw, secrets, move=None):
        self.gw = gw
        self.secrets = secrets
        self.repo = secrets.repo
        self.move = move  # a callable returning the Move to OneMind service, or None
        self.lock = Lock()

    def action(self) -> FeatureAction:
        return FeatureAction("sensitive", self.apply, requesters=frozenset(), check=self.check, release=self.release)

    def request(self, p: Principal, sealed: list[dict], job_id: str | None, key: str) -> tuple[dict, bool]:
        if not p.is_owner:
            raise ApiError(403, "permission_denied", "Only an owner may import passwords into the Vault")
        move = self.move() if job_id and self.move else None
        if job_id:
            if move is None:
                raise ApiError(409, "conflict", "Move to OneMind is not available on this box", reason="unavailable")
            move.view(p, job_id)  # 404 for a move that is not the caller's
        buf = bytearray()
        try:
            for i, part in enumerate(sealed):
                buf.extend(self.secrets.key.open_sealed(part, import_context(i)))
        except SealedInputError:
            buf[:] = bytes(len(buf))
            raise ApiError(422, "conflict", "The sealed export could not be read", reason="bad_sealed") from None
        kind, rows = read_export(buf)
        taken = {name for name, _, _ in self.repo.metadata(VAULT_NAMESPACE, KEY, "", 100_000)}
        entries = logins(rows, taken)
        good = [e for e in entries if e.value is not None]
        if not good:
            raise ApiError(422, "conflict", "No entry in this export can come into the Vault", reason="empty_file")
        prints = {e.name: self.secrets.key.fingerprint(VAULT_NAMESPACE, e.name, e.value) for e in good}
        params = {"format": kind, "count": len(good), "skipped": len(entries) - len(good),
                  "names": sorted(prints), "job_id": job_id,
                  "fingerprint": sha256("\n".join(f"{n}:{f}" for n, f in sorted(prints.items())).encode()).hexdigest()}
        ledger_key = "vault-import:" + sha256(f"{p.id}\0{key}".encode()).hexdigest()
        with self.lock:
            action, created = self.gw.actions.request_feature(p, TYPE, params, idempotency_key=ledger_key,
                                                              expires_at=self.gw.clock() + DEFAULT_TTL)
            if action["type"] != TYPE or action["params"] != params or not same_requester(action["requested_by"], p):
                raise ApiError(409, "conflict", "Idempotency-Key was used for a different Vault import")
            if action["state"] == "awaiting_approval" and not self.repo.staged(action["id"]):
                staged = []
                for e in good:
                    nonce, ct = self.secrets.key.encrypt(e.value.encode("utf-8"), f"onemind/vault/v1\0{e.name}\0{1}".encode())
                    staged.append(StagedValue(e.name, KEY, "set", ct, nonce, self.secrets.key.key_id, prints[e.name]))
                self.repo.stage(action["id"], VAULT_NAMESPACE, staged, p.id, self.gw.clock())
                self.discard_decided(action["id"])
        if move is not None and created:
            move.track(p, job_id, "passwords", "file", len(entries),
                       [(e.name, e.site, e.problem, None if e.problem else "Waiting for your approval in Needs you")
                        for e in entries])
        return action, created

    def _staged(self, action) -> list[StagedValue] | None:
        rows = {r.name: r for r in self.repo.staged(action.id)}
        names = action.params["names"]
        if set(rows) != set(names) or any(r.key_id != self.secrets.key.key_id or not r.ciphertext for r in rows.values()):
            return None
        return [rows[n] for n in names]

    def check(self, action) -> str | None:
        if any(self.repo.version(VAULT_NAMESPACE, n, KEY) for n in action.params["names"]):
            return "A Vault entry with one of these names was added meanwhile; import the export again"
        if self._staged(action) is None:
            return "The staged passwords are unavailable; import the export again"
        return None

    def release(self, action) -> None:
        self.discard_decided(action.id)
        saved = self.gw.actions.repo.get(action.id)
        if saved is not None and saved.state in TERMINAL and saved.state != "succeeded":
            self._mark(action, None, f"Not imported: the request was {saved.state.replace('_', ' ')}")

    def discard_decided(self, action_id: str) -> None:
        saved = self.gw.actions.repo.get(action_id)
        if saved is not None and saved.state in TERMINAL:
            self.secrets.discard(action_id)

    def apply(self, action, finish) -> None:
        with self.lock:
            rows = self._staged(action)
            approved = self.gw.actions.repo.get(action.id)
            approver = approved.decided_by if approved else None
            if rows is None or not approver or approver.get("kind") != "person" or approver.get("role") != "owner":
                finish(ExecResult("failed", "The staged passwords or owner approval is unavailable"))
                return
            values = [NewValue(r.name, KEY, r.ciphertext, r.nonce, r.key_id, 1, "owner", r.fingerprint) for r in rows]
            taken = self.repo.commit_new(VAULT_NAMESPACE, values, action.id, approver["id"], self.gw.clock())
            if taken:
                finish(ExecResult("failed", f"{len(taken)} names were taken meanwhile; nothing was imported"))
                return
            stored = self.repo.current(VAULT_NAMESPACE)
            ok = [v.name for v in values if (s := stored.get((v.name, KEY))) and s.fingerprint == v.fingerprint]
            self.gw.events.publish_event("vault", "imported", {"count": len(ok)}, principal=approver, action_id=action.id)
            self._mark(action, set(ok), None)
            finish(ExecResult("succeeded", f"{len(ok)} passwords saved in the Vault"))

    def _mark(self, action, verified: set[str] | None, problem: str | None) -> None:
        job_id = action.params.get("job_id")
        move = self.move and self.move()
        if job_id and move:
            move.confirm(job_id, "passwords", "file", action.params["names"], verified or set(), problem)
