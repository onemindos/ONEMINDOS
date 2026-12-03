# SPDX-License-Identifier: Apache-2.0
"""Owner-scoped device authorization and offline copies for Google Drive."""

import json
import re

from ..auth import Principal
from ..errors import ApiError
from .google_drive import GoogleDriveProvider
from .import_records import RecordImporter
from .service import ConnectorService, _namespace

PROVIDER = GoogleDriveProvider.id
CALENDAR_BLOCKED = "Google does not grant Calendar access through device authorization."


class DriveConnector:
    def __init__(self, connectors: ConnectorService, builtins, clock, provider: GoogleDriveProvider):
        self.connectors = connectors
        self.builtins = builtins
        self.clock = clock
        self.provider = provider

    def _namespace(self, actor: Principal) -> str:
        if not actor.is_owner:
            raise ApiError(403, "permission_denied", "Only an owner may connect an external account")
        return _namespace(PROVIDER, actor)

    def _store(self, namespace: str, actor: Principal, profile: dict) -> None:
        self.connectors.secrets.store_connector_profile(namespace, actor, json.dumps(profile))

    def _status(self, profile: dict) -> dict:
        result = {"provider": PROVIDER, "connected": bool(profile.get("refresh_token")),
                  "move_offer": False, "last": profile.get("last")}
        pending = profile.get("pending")
        now = self.clock().timestamp()
        if pending and now < pending["expires_at"]:
            result["authorization"] = {
                **{key: pending[key] for key in ("user_code", "verification_url", "interval")},
                "retry_after_seconds": max(0, int(pending["next_poll_at"] - now + 0.999)),
            }
        return result

    def status(self, actor: Principal) -> dict:
        return self._status(self.connectors._profile(self._namespace(actor)))

    def start(self, actor: Principal, request_key: str, sealed: dict, client_id: str | None) -> dict:
        namespace = self._namespace(actor)
        if not client_id or not re.fullmatch(r"[a-zA-Z0-9_-]{1,160}\.apps\.googleusercontent\.com", client_id):
            raise ApiError(422, "conflict", "Supply this device application's Google OAuth client ID",
                           reason="invalid_source")
        secret = self.connectors._open(PROVIDER, sealed)
        with self.connectors.lock:
            profile = self.connectors._profile(namespace)
            if request_key == profile.get("start_key"):
                if (client_id, secret) != (profile["client_id"], profile["client_secret"]):
                    raise ApiError(409, "conflict", "Idempotency-Key was used for a different connection")
                return self._status(profile)
            grant = self.provider.begin(client_id)
            now = self.clock().timestamp()
            profile = {"client_id": client_id, "client_secret": secret, "start_key": request_key,
                       "pending": {"device_code": grant.device_code, "user_code": grant.user_code,
                                   "verification_url": grant.verification_url,
                                   "interval": grant.interval, "expires_at": now + grant.expires_in,
                                   "next_poll_at": now + grant.interval}}
            self._store(namespace, actor, profile)
            return self._status(profile)

    def sync(self, actor: Principal, request_key: str, *, notes_allowed: bool) -> dict:
        namespace = self._namespace(actor)
        with self.connectors.lock:
            profile = self.connectors._profile(namespace)
            if request_key == profile.get("last_key"):
                return self._status(profile)
            if not profile:
                raise ApiError(409, "stale_precondition", "Start Google Drive authorization first")
            credentials = (profile["client_id"], profile["client_secret"])
            if pending := profile.get("pending"):
                now = self.clock().timestamp()
                if now >= pending["expires_at"]:
                    self._store(namespace, actor, {})
                    raise ApiError(409, "expired", "Google Drive authorization expired. Start again.")
                if now < pending["next_poll_at"]:
                    return self._status(profile)
                pending["next_poll_at"] = now + pending["interval"]
                self._store(namespace, actor, profile)
                tokens = self.provider.poll(*credentials, pending["device_code"])
                if tokens == "authorization_pending":
                    return self._status(profile)
                if tokens == "slow_down":
                    pending["interval"] += 5
                    pending["next_poll_at"] = self.clock().timestamp() + pending["interval"]
                    self._store(namespace, actor, profile)
                    return self._status(profile)
                if isinstance(tokens, str):
                    self._store(namespace, actor, {})
                    raise ApiError(409, "expired", "Google Drive authorization ended. Start again.")
            else:
                tokens = self.provider.refresh(*credentials, profile["refresh_token"])
            profile.pop("pending", None)
            if profile.get("refresh_token") != tokens.refresh_token:
                profile["refresh_token"] = tokens.refresh_token
                self._store(namespace, actor, profile)
            snapshot = self.provider.snapshot(tokens.access_token)
            path = self.connectors.files.publish_import(actor, PROVIDER, snapshot.files)
            if notes_allowed:
                importer = RecordImporter(self.builtins.records, self.builtins.registry, actor, PROVIDER)
                for source_id, (title, markdown) in snapshot.notes.items():
                    if title.strip() and len(markdown) <= 65536:
                        importer.note(source_id, title.strip()[:200], markdown)
            profile.update(last_key=request_key, last={
                "tasks": 0, "projects": 0, "created": 0, "snapshot_path": path,
                "files": snapshot.copied, "skipped": snapshot.skipped,
            })
            self._store(namespace, actor, profile)
            return self._status(profile)
