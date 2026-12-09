# SPDX-License-Identifier: Apache-2.0
"""Recovery bundle download and approved import (BOX-EXPORT-IMPORT.md §6, §8, §9; phases 3 and 4 for layer a).

> **In plain words.** `onemind box export` asks the owner to approve one encrypted `.omb` file of this box's
> settings. The printed kit always opens it; an optional passphrase opens it too. `onemind box inspect` opens such
> a file in memory and shows, field by field, what an import would change. `onemind box import` files that plan as
> a `box.import` approval; nothing changes until the owner approves it with step-up.

Rules this module keeps:
- the bundle never exists in clear outside the gateway's memory: it is sealed before it is stored or sent (§8.2);
- the recovery key and passphrase are held in memory only, for the life of one request (§8.9), never in the
  action's params, the audit or an event;
- the export is signed with the owner-certified export key (`ONEMIND_BACKUPS_COPY_KEYS_DIR`, the same key the
  sovereign copies use) and an import refuses any signer the kit's fabric root did not certify (§4.3);
- import writes only layer a's safe sections (box name, time zone, update policy). Destinations, the content tier
  and every other layer stay owner tasks and are listed as such (§6.2 step 9).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import io
import json
import re
import tarfile
import threading
from dataclasses import dataclass
from datetime import datetime, timedelta

from cryptography.exceptions import UnsupportedAlgorithm
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import load_pem_private_key

from .. import __version__
from ..actions import FeatureAction
from ..automation.store import AutomationRepository
from ..backups.kit import OwnerKey, parse_typed_key
from ..errors import ApiError
from ..executors import ExecResult
from ..ledger import utc
from . import box_config
from .envelope import kit_recipient_public_key, open_bundle, seal_bundle
from .manifest import BundleRefused, Source, build_manifest, canonical, check_layer, check_manifest, sha256
from .sovereign import archive

EXPORT = "box.export.download"
IMPORT = "box.import"
MAX_BUNDLE = 1 << 20
FILE_TTL = timedelta(hours=1)
HELD_TTL = timedelta(hours=1)
IMPORTABLE = ("box_config",)
_MEMBER = r"(?:manifest|layers/[a-z_]+)\.json"


def owner_key(typed: str) -> OwnerKey:
    """The kit's owner key from the typed recovery key (dashes, spaces and case do not matter)."""
    password = parse_typed_key(typed)
    if password is None:
        raise ApiError(422, "conflict", "expected the printed recovery key")
    text = password.replace("-", "")
    check = base64.b32encode(hashlib.sha256(text.encode()).digest()).decode()[:4]
    return OwnerKey(tuple(password.split("-")), check)


def unpack(payload: bytes) -> tuple[dict, bool, list[str], dict[str, dict]]:
    """(manifest, newer_minor, unknown layers, known layer documents) from a bundle payload; refuses anything odd."""
    files: dict[str, bytes] = {}
    try:
        with tarfile.open(fileobj=io.BytesIO(payload), mode="r:") as tar:
            for member in tar:
                if (len(files) >= 16 or member.type != tarfile.REGTYPE or member.name in files
                        or not re.fullmatch(_MEMBER, member.name) or not 0 < member.size <= len(payload)):
                    raise BundleRefused(["unexpected file inside the bundle"])
                files[member.name] = tar.extractfile(member).read()
    except tarfile.TarError:
        raise BundleRefused(["the bundle payload is not a OneMind archive"]) from None
    raw = files.pop("manifest.json", None)
    if raw is None:
        raise BundleRefused(["the bundle has no manifest"])
    try:
        doc = json.loads(raw)
    except ValueError:
        raise BundleRefused(["the manifest is not JSON"]) from None
    if canonical(doc) != raw:
        raise BundleRefused(["the manifest is not canonical JSON"])
    checked = check_manifest(doc)
    for entry in doc["layers"]:  # a newer layer's file is listed but not read
        if entry["id"] in checked.unknown_layers:
            files.pop(entry["path"], None)
    layers: dict[str, dict] = {}
    for entry in checked.manifest["layers"]:
        data = files.pop(entry["path"], None)
        if data is None:
            raise BundleRefused([f"{entry['path']}: listed in the manifest but missing"])
        check_layer(entry, data)
        layer = json.loads(data)
        if canonical(layer) != data:
            raise BundleRefused([f"{entry['path']}: not canonical JSON"])
        layers[entry["id"]] = layer
    if files:
        raise BundleRefused(["the bundle holds files its manifest does not list"])
    return checked.manifest, checked.newer_minor, checked.unknown_layers, layers


@dataclass(frozen=True)
class Opened:
    sha256: str
    manifest: dict
    unknown_layers: list[str]
    layer: box_config.Checked


def _safe(doc: dict) -> dict:
    return {"box": doc["box"], "updates": doc["updates"]}


class BoxBundles:
    """The `box.export.download` and `box.import` owner actions."""

    def __init__(self, gw, backups):
        self.gw = gw
        self.backups = backups
        self._lock = threading.RLock()
        self._held: dict[str, tuple[str, str | None, datetime]] = {}  # action id -> (recovery key, passphrase, expiry)
        self._files: dict[str, tuple[bytes, datetime]] = {}  # action id -> (sealed bundle, expiry)
        # Sensitive: always the owner, with passkey step-up where passkeys exist; never a standing approval or an
        # automation (§8.1, §8.3). Plan-bound, so the owner approves exactly the import preview shown.
        gw.actions.register_type(EXPORT, FeatureAction("sensitive", self._export, release=self._forget))
        gw.actions.register_type(IMPORT, FeatureAction("sensitive", self._import, check=self._recheck, bind_plan=True))

    # ---- keys -------------------------------------------------------------------------------------------------

    def _credentials(self) -> tuple[Ed25519PrivateKey, dict]:
        directory = self.backups.s.copy_keys_dir
        box = self.gw.settings.node_id
        if directory is None or not box:
            raise ApiError(409, "stale_precondition", "provision the owner-certified export key on this box first")
        try:
            keyfile = directory / "export.key"
            if keyfile.stat().st_mode & 0o077:
                raise ApiError(409, "stale_precondition", "the export key must be readable only by the gateway's user")
            key = load_pem_private_key(keyfile.read_bytes(), password=None)
            trust = json.loads((directory / "trust.json").read_bytes())
        except (OSError, ValueError, TypeError, UnsupportedAlgorithm):
            raise ApiError(409, "stale_precondition", "the owner-certified export key is missing or unreadable") from None
        cert = trust.get("bundle_certificate") if isinstance(trust, dict) else None
        if not isinstance(key, Ed25519PrivateKey) or not isinstance(cert, dict):
            raise ApiError(409, "stale_precondition",
                           "certify the export key again with `onemind backup copy certify` to add the bundle certificate")
        try:
            root = base64.b64decode(trust["root"], validate=True)
            valid = (cert.get("root") == root.hex() and cert.get("source_instance_id") == box
                     and cert.get("public_key") == key.public_key().public_bytes_raw().hex())
        except (KeyError, ValueError, TypeError):
            valid = False
        if not valid:
            raise ApiError(409, "stale_precondition", "the bundle certificate does not match this box's export key")
        return key, cert

    def root_fingerprint(self) -> str | None:
        """This box's own fabric root pin, for an import onto the same box (§7.1 Restore)."""
        directory = self.backups.s.copy_keys_dir
        try:
            trust = json.loads((directory / "trust.json").read_bytes())
            return sha256(base64.b64decode(trust["root"], validate=True))
        except (AttributeError, OSError, ValueError, TypeError, KeyError):
            return None

    def _kit_matches(self, typed: str) -> bool:
        kit = self.backups.repo.kit()
        return (kit is not None and kit.state == "confirmed"
                and hmac.compare_digest(owner_key(typed).fingerprint, kit.fingerprint))

    def _forget(self, action) -> None:
        with self._lock:
            self._held.pop(action.id, None)

    # ---- export -----------------------------------------------------------------------------------------------

    def preview(self) -> dict:
        """What an export holds now: the layers, their sizes and what is left out. Writes nothing."""
        layer, excluded = box_config.layer(self.gw.db)
        manifest = build_manifest(Source(self.gw.settings.node_id or "unprovisioned", None, __version__), [layer],
                                  now=utc(self.gw.clock()), excluded=excluded)
        return {"layers": manifest["layers"], "excluded": manifest["excluded"],
                "not_yet": [layer_id for layer_id in ("people", "policies", "apps", "app_data_refs", "fabric", "box_keys")]}

    def request_export(self, principal, recovery_key: str, passphrase: str | None, idempotency_key: str,
                       reason: str | None):
        now = utc(self.gw.clock())
        with self._lock:
            self._held = {k: v for k, v in self._held.items() if v[2] > now}
            existing = self.gw.repo.get_by_idempotency_key(idempotency_key)
            if existing is not None and existing.type != EXPORT:
                raise ApiError(409, "conflict", "idempotency key was used for a different request")
            if existing is None:
                if not self._kit_matches(recovery_key):
                    raise ApiError(409, "stale_precondition", "the confirmed owner recovery key is required")
                self._credentials()
                try:
                    box_config.collect(self.gw.db)
                except BundleRefused:
                    raise ApiError(409, "conflict", "box settings did not pass the bundle checks") from None
            params = {"layers": list(IMPORTABLE), "to": "download", "passphrase": passphrase is not None}
            if existing is not None and existing.params != params:
                raise ApiError(409, "conflict", "idempotency key was used for a different request")
            action, created = self.gw.actions.request_feature(
                principal, EXPORT, params, idempotency_key=idempotency_key, expires_at=now + HELD_TTL,
                reason=reason, audit_extra={"credentials": "provided"})
            if created:
                self._held[action["id"]] = (recovery_key, passphrase, now + HELD_TTL)
        return action, created

    def _export(self, action, finish) -> None:
        with self._lock:
            held = self._held.pop(action.id, None)
        now = utc(self.gw.clock())
        if held is None or held[2] <= now:
            finish(ExecResult("failed", "the recovery key is no longer in memory; request the export again"))
            return
        recovery_key, passphrase, _ = held
        try:
            if not self._kit_matches(recovery_key):
                raise BundleRefused(["the recovery kit changed after the request"])
            key, cert = self._credentials()
            layer, excluded = box_config.layer(self.gw.db)
            box_name = json.loads(layer.data)["box"]["box_name"] or "onemind"
            manifest = build_manifest(Source(cert["source_instance_id"], box_name, __version__), [layer],
                                      now=now, excluded=excluded)
            kit = owner_key(recovery_key)
            bundle = seal_bundle(archive(manifest, [layer]), kit_public_key=kit_recipient_public_key(kit),
                                 export_key=key, certificate=cert, box_name=box_name, created_at=now,
                                 passphrase=passphrase)
            # Prove the file opens with the kit before handing it over.
            open_bundle(bundle, root_fingerprint=sha256(bytes.fromhex(cert["root"])), owner_key=kit)
        except (ApiError, BundleRefused, ValueError, UnsupportedAlgorithm):
            finish(ExecResult("failed", "the bundle could not be sealed; check the export key and the recovery kit"))
            return
        digest = sha256(bundle)
        with self._lock:
            self._files = {k: v for k, v in self._files.items() if v[1] > now}
            self._files[action.id] = (bundle, now + FILE_TTL)
        summary = {"export_id": action.id, "layers": list(IMPORTABLE), "size": len(bundle), "sha256": digest,
                   "to": "download", "file": f"/v1/box/exports/{action.id}/file",
                   "filename": f"onemind-{box_name}-{now:%Y%m%d}.omb", "expires_at": (now + FILE_TTL).isoformat()}
        self.gw.audit.append("box.export.completed", action.requested_by, action.id,
                             {k: summary[k] for k in ("layers", "size", "sha256", "to")})
        finish(ExecResult("succeeded", "recovery bundle sealed; download it within an hour", [summary]))

    def take_file(self, principal, export_id: str) -> tuple[bytes, str]:
        """The sealed bundle, once. The approved export's requester or another owner session may collect it."""
        action = self.gw.repo.get(export_id)
        if action is None or action.type != EXPORT or action.state != "succeeded":
            raise ApiError(404, "not_found", "no such finished export")
        now = utc(self.gw.clock())
        with self._lock:
            held = self._files.pop(export_id, None)
        if held is None or held[1] <= now:
            raise ApiError(404, "not_found", "this export was already downloaded or has expired; export again")
        bundle = held[0]
        self.gw.audit.append("box.export.downloaded", principal.as_dict(), export_id,
                             {"sha256": sha256(bundle), "size": len(bundle)})
        steps = (action.result or {}).get("steps") or [{}]
        filename = steps[0].get("filename", "onemind.omb")
        return bundle, filename

    # ---- import -----------------------------------------------------------------------------------------------

    def open(self, bundle: bytes, root_fingerprint: str | None, recovery_key: str | None,
             passphrase: str | None) -> Opened:
        if (recovery_key is None) == (passphrase is None):
            raise ApiError(422, "conflict", "send exactly one of recovery_key or passphrase")
        if len(bundle) > MAX_BUNDLE:
            raise ApiError(413, "payload_too_large", "the bundle is larger than this box accepts")
        root = root_fingerprint or self.root_fingerprint()
        if root is None:
            raise ApiError(422, "conflict", "send the fabric root fingerprint printed with the recovery kit")
        kit = owner_key(recovery_key) if recovery_key is not None else None
        try:
            opened = open_bundle(bundle, root_fingerprint=root, owner_key=kit, passphrase=passphrase)
            manifest, newer, unknown, layers = unpack(opened.payload)
            if manifest["source"]["instance_id"] != opened.source_instance_id:
                raise BundleRefused(["the manifest names another box than the signed header"])
            if "box_config" not in layers:
                raise BundleRefused(["this bundle has no box settings layer"])
            layer = box_config.check(layers["box_config"], newer_minor=newer)
        except BundleRefused as exc:
            raise ApiError(422, "conflict", "bundle refused: " + "; ".join(exc.problems[:3])) from None
        except ValueError:
            raise ApiError(422, "conflict", "bundle refused: invalid recovery bundle or credential") from None
        return Opened(sha256(bundle), manifest, unknown, layer)

    def _current(self) -> dict:
        doc, _ = box_config.collect(self.gw.db, validate=False)
        return doc

    def inspect(self, opened: Opened) -> dict:
        plan = box_config.plan(self._current(), opened.layer)
        listed = [entry["id"] for entry in opened.manifest["layers"]]
        return {
            "bundle_sha256": opened.sha256,
            "source": {**opened.manifest["source"], "created_at": opened.manifest["created_at"]},
            "layers": [{"id": layer_id, "importable": layer_id in IMPORTABLE} for layer_id in listed],
            "unknown_layers": opened.unknown_layers,
            "excluded": opened.manifest["excluded"],
            "skipped": opened.layer.skipped,
            "plan": plan,
        }

    def request_import(self, principal, opened: Opened, sections: list[str], idempotency_key: str,
                       reason: str | None):
        chosen = sorted(set(sections))
        if not chosen or not set(chosen) <= box_config.SAFE_SECTIONS:
            raise ApiError(422, "conflict", f"choose sections from {sorted(box_config.SAFE_SECTIONS)}")
        existing = self.gw.repo.get_by_idempotency_key(idempotency_key)
        if existing is not None:
            if (existing.type != IMPORT or existing.requested_by["id"] != principal.id
                    or existing.params.get("bundle_sha256") != opened.sha256 or existing.params.get("sections") != chosen):
                raise ApiError(409, "conflict", "idempotency key was used for a different request")
            return self.gw.actions.request_feature(principal, IMPORT, existing.params, idempotency_key=idempotency_key,
                                                   expires_at=existing.expires_at)
        current = self._current()
        plan = [line for line in box_config.plan(current, opened.layer) if line["section"] in chosen]
        if not any(line["action"] == "change" for line in plan):
            raise ApiError(409, "conflict", "this box already matches the chosen sections of the bundle")
        source = opened.manifest["source"]
        params = {
            "bundle_sha256": opened.sha256, "source": source["instance_id"], "source_box_name": source["box_name"],
            "created_at": opened.manifest["created_at"], "sections": chosen,
            "doc": _safe(opened.layer.doc), "skipped": opened.layer.skipped,
            "base": sha256(canonical(_safe(current))), "changes": plan,
            "owner_tasks": [f"{line['section']} {line['field']}"
                            for line in box_config.plan(current, opened.layer) if line["action"] == "needs_owner"],
        }
        return self.gw.actions.request_feature(principal, IMPORT, params, idempotency_key=idempotency_key,
                                               expires_at=utc(self.gw.clock()) + timedelta(hours=24), reason=reason,
                                               pending_cap=True)

    def _recheck(self, action) -> str | None:
        if sha256(canonical(_safe(self._current()))) != action.params["base"]:
            return "This box's settings changed since the import was previewed. Inspect the bundle again."
        return None

    def _import(self, action, finish) -> None:
        params = action.params
        problem = self._recheck(action)
        if problem:
            finish(ExecResult("failed", problem))
            return
        windows = AutomationRepository(self.gw.db)
        try:
            written = box_config.apply(
                self.gw.db, box_config.Checked(params["doc"], params["skipped"]), now=utc(self.gw.clock()),
                by=action.decided_by or action.requested_by, sections=frozenset(params["sections"]),
                window_exists=lambda window_id: windows.get_window(window_id) is not None)
        except BundleRefused as exc:
            finish(ExecResult("failed", "import refused: " + "; ".join(exc.problems[:3])))
            return
        summary = {"bundle_sha256": params["bundle_sha256"], "source": params["source"], "written": written,
                   "owner_tasks": params["owner_tasks"]}
        self.gw.audit.append("box.import.completed", action.requested_by, action.id, summary)
        finish(ExecResult("succeeded", "box settings imported", [summary]))
