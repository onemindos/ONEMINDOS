# SPDX-License-Identifier: Apache-2.0
"""Move to OneMind jobs: kinds, paths, the three numbers, and the clean-up lock (see __init__.py)."""

from __future__ import annotations

import hashlib
import logging
import secrets
from datetime import datetime
from uuid import UUID

from ..auth import Principal
from ..connectors.import_records import RecordImporter
from ..errors import ApiError
from ..ledger import iso, utc
from .parsers import Entry, read_icalendar, read_vcards
from .settings import MoveInSettings
from .store import MoveJobRow, MoveRepository

log = logging.getLogger("onemind.move_in")

PERSON_ROLES = ("owner", "adult", "teen", "child")
RECORD_APPS = {"contacts": "contacts", "calendar": "calendar"}
TRIAL_BANNER = ("Trial box: what you bring stays in this trial. Move it to your real box later with box export. "
                "Clean-up at the source stays locked here.")
PROBLEMS_SHOWN = 50


def _paths(photos_on: bool, contacts_on: bool, calendar_on: bool, vault_on: bool) -> list[dict]:
    """Every kind with every path, ready or not, and the reason. Most private path first."""
    def ready(on: bool, why_off: str) -> dict:
        return {"state": "ready", "reason": None} if on else {"state": "unavailable", "reason": why_off}

    def coming(reason: str) -> dict:
        return {"state": "coming", "reason": reason}

    exports = "Google Takeout, Apple and Microsoft archive readers are not built yet"
    return [
        {"kind": "photos", "lands_in": "photos", "paths": [
            {"path": "phone", **ready(photos_on, "Photos is not turned on on this box")},
            {"path": "file", **coming(exports)}]},
        {"kind": "contacts", "lands_in": "contacts", "paths": [
            {"path": "phone", **ready(contacts_on, "The Contacts app is switched off on this box")},
            {"path": "file", **ready(contacts_on, "The Contacts app is switched off on this box")},
            {"path": "connector", **coming("No contacts connector exists yet")}]},
        {"kind": "calendar", "lands_in": "calendar", "paths": [
            {"path": "phone", **ready(calendar_on, "The Calendar app is switched off on this box")},
            {"path": "file", **ready(calendar_on, "The Calendar app is switched off on this box")},
            {"path": "connector", "state": "unavailable",
             "reason": "The Google Calendar connector is blocked (device_scope_unavailable)"}]},
        {"kind": "notes", "lands_in": "notes", "paths": [{"path": "file", **coming(exports)}]},
        {"kind": "files", "lands_in": "files", "paths": [
            {"path": "file", **coming("Move to OneMind does not count files yet; Files sync and the Drive connector work today")}]},
        {"kind": "passwords", "lands_in": "vault", "paths": [
            {"path": "file", **ready(vault_on, "Only the owner can import passwords into the Vault")}]},
    ]


def source_key(path: str, source_id: str) -> str:
    return hashlib.sha256(f"{path}\0{source_id}".encode()).hexdigest()


class MoveService:
    def __init__(self, gw, settings: MoveInSettings, repo: MoveRepository, builtins, photos=None):
        self.gw = gw
        self.s = settings
        self.repo = repo
        self.builtins = builtins
        self.photos = photos

    # ---- who and what ----------------------------------------------------------------------
    def person(self, p: Principal, attempted: str = "use Move to OneMind") -> str:
        if p.kind != "person" or p.role not in PERSON_ROLES:
            self.gw.audit.append("authz.denied", p.as_dict(), None, {"attempted": attempted, "reason": "permission_denied"})
            raise ApiError(403, "permission_denied", "Move to OneMind needs a person's own sign-in with a Home on this box")
        return p.id

    def _app_on(self, app_id: str, p: Principal) -> bool:
        app = self.builtins.registry.get(app_id)
        return (app is not None and app.state == "records" and p.role in app.roles
                and app_id not in self.gw.disabled_apps())

    def _photos_on(self) -> bool:
        return self.photos is not None and self.photos.settings.enabled

    def catalog(self, p: Principal) -> list[dict]:
        self.person(p)
        return _paths(self._photos_on(), self._app_on("contacts", p), self._app_on("calendar", p), p.is_owner)

    def _path_ready(self, p: Principal, kind: str, path: str) -> None:
        for row in self.catalog(p):
            if row["kind"] == kind:
                for option in row["paths"]:
                    if option["path"] == path:
                        if option["state"] != "ready":
                            raise ApiError(409, "conflict", f"{kind} from {path}: {option['reason']}", reason=option["state"])
                        return
        raise ApiError(422, "conflict", f"{kind} cannot come by the {path} path", reason="unknown_path")

    # ---- jobs ------------------------------------------------------------------------------
    def start(self, p: Principal) -> tuple[dict, bool]:
        owner = self.person(p)
        row = self.repo.open_job(owner)
        if row is not None:
            return self.view(p, row.id), False
        now = utc(self.gw.clock())
        row = MoveJobRow(id="mj_" + secrets.token_hex(12), owner=owner, trial=self.s.trial_box,
                         created_at=now, updated_at=now)
        self.repo.add_job(row)
        self.gw.events.publish_event("move", "started", {"job_id": row.id, "trial": row.trial},
                                     principal=p.as_dict())
        return self.view(p, row.id), True

    def _job(self, p: Principal, job_id: str) -> MoveJobRow:
        row = self.repo.job(self.person(p), job_id)
        if row is None:
            raise ApiError(404, "not_found", "No such move on this box")
        return row

    def jobs(self, p: Principal) -> list[dict]:
        return [self.view(p, row.id) for row in self.repo.jobs(self.person(p))]

    def view(self, p: Principal, job_id: str) -> dict:
        job = self._job(p, job_id)
        trial = job.trial or self.s.trial_box
        kinds = [self._kind_view(p, job, k, trial) for k in self.repo.kinds(job.id)]
        return {"id": job.id, "trial": trial, "banner": TRIAL_BANNER if trial else None,
                "created_at": iso(job.created_at), "updated_at": iso(job.updated_at), "as_of": iso(self.gw.clock()),
                "kinds": kinds}

    def _kind_view(self, p: Principal, job: MoveJobRow, k, trial: bool) -> dict:
        unit = {"photos": self.s.photos_unit, "passwords": self.s.vault_unit}.get(k.kind, self.s.records_unit)
        cut = self.repo.cut(unit) if unit else None
        if k.kind == "photos":
            total = safe = failed = 0
            if k.photos_source_id and self._photos_on() and self.photos.repo.get_source(p.id, k.photos_source_id):
                total, _, safe = self.photos.repo.coverage(k.photos_source_id, None, cut)
            items, verified = total, total  # a photo receipt exists only for digest-verified bytes
        else:
            items, verified, safe, failed = self.repo.counts(job.id, k.kind, cut)
        found = max(k.found or 0, items)
        return {"kind": k.kind, "path": k.path, "found": found, "verified": verified,
                "in_verified_backup": safe, "failed": failed,
                "problems": [{"label": i.label, "problem": i.problem, "note": i.note}
                             for i in self.repo.problems(job.id, k.kind, PROBLEMS_SHOWN)],
                "cleanup": self._cleanup(trial, found, safe, bool(unit)), "updated_at": iso(k.updated_at)}

    @staticmethod
    def _cleanup(trial: bool, found: int, safe: int, unit: bool) -> dict:
        if trial:
            reason = "This is a trial box: clean-up at the source stays locked until you move to your real box."
        elif not found:
            reason = "Nothing has been found at the source yet."
        elif not unit:
            reason = "This box's backup does not include what was brought in yet, so none of it is in a verified backup."
        elif safe < found:
            reason = f"{found - safe} of {found} are not in a verified backup yet."
        else:
            return {"locked": False, "safe_to_remove": safe,
                    "reason": f"Safe to remove from the source: {safe} of {found} are in a verified backup. "
                              "OneMind deletes nothing there; remove them in the source's own app if you want to."}
        return {"locked": True, "safe_to_remove": safe if not trial and unit else 0, "reason": reason}

    def report_found(self, p: Principal, job_id: str, kind: str, path: str, found: int,
                     photos_source_id: str | None) -> dict:
        job = self._job(p, job_id)
        self._path_ready(p, kind, path)
        if kind == "photos":
            if not photos_source_id or self.photos.repo.get_source(p.id, photos_source_id) is None:
                raise ApiError(422, "conflict", "photos needs this phone's photo backup source id", reason="photos_source")
        elif photos_source_id:
            raise ApiError(422, "conflict", "photos_source_id is only for photos", reason="photos_source")
        self.repo.put_kind(job.id, kind, path, found, photos_source_id, utc(self.gw.clock()))
        return self.view(p, job.id)

    # ---- bringing records in ---------------------------------------------------------------
    def import_entries(self, p: Principal, job_id: str, kind: str, path: str, entries: list[Entry],
                       found: int | None) -> dict:
        job = self._job(p, job_id)
        if kind not in RECORD_APPS:
            raise ApiError(422, "conflict", f"{kind} does not come in as records", reason="unknown_path")
        self._path_ready(p, kind, path)
        now = utc(self.gw.clock())
        known = {k.kind: k for k in self.repo.kinds(job.id)}.get(kind)
        self.repo.put_kind(job.id, kind, path, found if found is not None else (known.found if known else None), None, now)
        importer = RecordImporter(self.builtins.records, self.builtins.registry, p, f"move-in:{path}", require_owner=False)
        app = self.builtins.registry[RECORD_APPS[kind]]
        imported = failed = 0
        for e in entries:
            key = source_key(path, e.source_id)
            record_id = verified = None
            problem = e.problem
            if problem is None:
                try:
                    entry = (importer.contact_input(**{k: v for k, v in e.fields.items()}) if kind == "contacts"
                             else importer.event_input(**e.fields))
                    rid = importer.put(app.id, e.source_id, entry)
                    record_id = str(rid)
                    problem, verified = self._read_back(app, rid, p, entry)
                except ApiError as exc:
                    problem = exc.message
            self.repo.put_item(job.id, kind, key, e.label, record_id=record_id, verified_at=verified,
                               problem=problem, note=e.note)
            imported += verified is not None
            failed += verified is None
        self.gw.events.publish_event("move", "imported", {"job_id": job.id, "kind": kind, "path": path,
                                                         "verified": imported, "failed": failed}, principal=p.as_dict())
        return self.view(p, job.id)

    def _read_back(self, app, record_id: UUID, p: Principal, entry) -> tuple[str | None, datetime | None]:
        """Read the stored record again and compare SHA-256 of title and body with what was sent."""
        try:
            stored = self.builtins.records.current(app, record_id, p)
        except ApiError:
            return "The box could not read the stored copy back", None
        digest = lambda title, body: hashlib.sha256(f"{title}\0{body}".encode()).hexdigest()  # noqa: E731
        if digest(stored.title, stored.body) != digest(entry.title, entry.body):
            return "On the box, but it differs from the source (changed on the box after an earlier move)", None
        # Read the clock after the read-back: a snapshot that started before this moment may miss it.
        return None, utc(self.gw.clock())

    def import_file(self, p: Principal, job_id: str, kind: str, text: str, time_zone: str | None) -> dict:
        self._job(p, job_id)  # who and which move first: a caller who may not move in never gets the box to read a file
        if len(text.encode("utf-8", "replace")) > self.s.max_file_bytes:
            raise ApiError(413, "too_large", "The export file is larger than this box reads in one go")
        entries = read_vcards(text) if kind == "contacts" else read_icalendar(text, time_zone) if kind == "calendar" else None
        if entries is None:
            raise ApiError(422, "conflict", f"{kind} has no export file reader yet", reason="unknown_path")
        if not entries:
            raise ApiError(422, "conflict", "No contacts or events were found in this file", reason="empty_file")
        return self.import_entries(p, job_id, kind, "file", entries, None)

    # ---- kinds another feature brings in (passwords: builtin_apps/vault/importer.py) -------------
    def track(self, p: Principal, job_id: str, kind: str, path: str, found: int,
              items: list[tuple[str, str, str | None, str | None]]) -> None:
        """Record what a request will bring: (name, label, problem, note) per entry, none verified yet."""
        job = self._job(p, job_id)
        self._path_ready(p, kind, path)
        self.repo.put_kind(job.id, kind, path, found, None, utc(self.gw.clock()))
        for name, label, problem, note in items:
            self.repo.put_item(job.id, kind, source_key(path, name), label, record_id=None, verified_at=None,
                               problem=problem, note=note)

    def confirm(self, job_id: str, kind: str, path: str, names: list[str], verified: set[str],
                problem: str | None) -> None:
        """After the request was decided: the names read back from the store are verified, the rest say why."""
        now = utc(self.gw.clock())
        for name in names:
            ok = name in verified
            self.repo.put_item(job_id, kind, source_key(path, name), "", record_id=None,
                               verified_at=now if ok else None,
                               problem=None if ok else problem or "The box could not read the stored entry back", note=None)

    # ---- the backup cut ----------------------------------------------------------------------
    def on_backup_verify(self, envelope: dict) -> None:
        """backup.verify.finished: each passed (unit, snapshot) whose run is known becomes a cut."""
        data = envelope.get("data") or {}
        units = {u for u in (self.s.records_unit, self.s.photos_unit, self.s.vault_unit) if u}
        runs = None
        for passed in data.get("passed") or []:
            unit, snap = (passed or {}).get("unit"), (passed or {}).get("snapshot_id")
            if unit not in units or not isinstance(snap, str) or not snap or len(snap) > 128:
                continue
            runs = runs if runs is not None else self.builtins_runs()
            started = next((r.started_at for r in runs for u in r.units or []
                            if u.get("unit") == unit and u.get("snapshot_id") == snap and u.get("state") == "succeeded"), None)
            if started is None:
                log.info("verify passed for a snapshot no run recorded: %s %s", unit, snap[:16])
                continue
            self.repo.add_cut(unit, snap, utc(started), utc(self.gw.clock()))

    def builtins_runs(self):
        from ..backups.store import BackupsRepository
        return BackupsRepository(self.gw.db).runs(200)

    def on_snapshot_removed(self, envelope: dict) -> None:
        data = envelope.get("data") or {}
        ids = data.get("snapshot_ids") or ([data["snapshot_id"]] if isinstance(data.get("snapshot_id"), str) else [])
        ids = [i for i in ids if isinstance(i, str) and i]
        if ids:
            self.repo.remove_cuts(ids, utc(self.gw.clock()))
