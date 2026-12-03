# SPDX-License-Identifier: Apache-2.0
"""Tables of the appstore feature (docs/leap/core/PLUMBING.md §3): settings values, exposure
tiers, community sources and their on-box scan records."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import JSON, DateTime, Integer, LargeBinary, String, and_, delete, func, select
from sqlalchemy.orm import Mapped, defer, mapped_column

from ..ledger import Base, utc
from ..store import FeatureSchema, SqlRepository

SCHEMA = FeatureSchema("appstore")  # version 1 = the shapes below


class SettingsRow(Base):
    __tablename__ = "appstore_settings"
    app_id: Mapped[str] = mapped_column(String(59), primary_key=True)
    data: Mapped[dict] = mapped_column(JSON)
    action_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ExposureRow(Base):
    __tablename__ = "appstore_exposure"
    app_id: Mapped[str] = mapped_column(String(59), primary_key=True)
    tier: Mapped[str] = mapped_column(String(16))
    action_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class SystemDisabledRow(Base):
    """A system app the owner switched off. The row is the switch: no row, the app is on. Volumes,
    secrets and settings are other tables and objects and are never touched by a disable."""
    __tablename__ = "appstore_system_disabled"
    app_id: Mapped[str] = mapped_column(String(59), primary_key=True)
    prior_status: Mapped[str] = mapped_column(String(16))  # installed | stopped | not_installed
    action_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    disabled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class SourceRow(Base):
    __tablename__ = "appstore_sources"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(20), unique=True)
    url: Mapped[str] = mapped_column(String(500))
    commit: Mapped[str] = mapped_column(String(40))
    added_by: Mapped[str] = mapped_column(String(200))
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    action_id: Mapped[str | None] = mapped_column(String(36), nullable=True)


class SourceScanRow(Base):
    __tablename__ = "appstore_source_scans"
    source_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    commit: Mapped[str] = mapped_column(String(40), primary_key=True)
    app_id: Mapped[str] = mapped_column(String(59), primary_key=True)
    result: Mapped[str] = mapped_column(String(8))
    checks: Mapped[dict] = mapped_column(JSON)
    scanned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ImageScanRow(Base):
    """Market 3.0 task 3: this box's latest scan of one image digest, resolved for one CPU arch. Every app
    that runs the same bytes shares it; an app's box record is built from the rows of the digests its
    manifests name now (boxscan.py), so a digest change always needs a new scan."""
    __tablename__ = "appstore_image_scans"
    digest: Mapped[str] = mapped_column(String(71), primary_key=True)  # the pinned digest the manifests name
    arch: Mapped[str] = mapped_column(String(16), primary_key=True)
    ref: Mapped[str] = mapped_column(String(300))
    arch_digest: Mapped[str] = mapped_column(String(71))  # the build for arch inside a multi-arch index
    result: Mapped[str] = mapped_column(String(8))  # pass | fail (an unavailable scan is never stored)
    reason: Mapped[str | None] = mapped_column(String(600), nullable=True)
    entry: Mapped[dict] = mapped_column(JSON)  # the scan.json images[] entry, with clamav {infected, signatures}
    sbom: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)  # gzip CycloneDX JSON
    scanner: Mapped[str] = mapped_column(String(40))
    scanned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class DesiredStateRow(Base):
    """Market 3.0 task 12: what the owner approved for one installed app (desired.py). k3s is only the
    actuator; the reconciler compares this row with what runs and never changes it on its own."""
    __tablename__ = "appstore_desired_state"
    app_id: Mapped[str] = mapped_column(String(59), primary_key=True)
    revision: Mapped[int] = mapped_column(Integer)
    version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    digests: Mapped[list] = mapped_column(JSON)  # the digest-pinned image refs the manifests name
    target_node: Mapped[str | None] = mapped_column(String(64), nullable=True)  # null: the box picked
    settings_hash: Mapped[str] = mapped_column(String(64))
    approval_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    risk: Mapped[str | None] = mapped_column(String(16), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


@dataclass(frozen=True)
class Desired:
    app_id: str
    revision: int
    version: str | None
    digests: tuple[str, ...]
    target_node: str | None
    settings_hash: str
    approval_id: str | None
    risk: str | None
    updated_at: datetime


class WatchRow(Base):
    """Market 3.0 task 8: something the daily and weekly re-check found about an installed app. kind is
    cve (a fixable CRITICAL the app's SBOM matches today), malware (ClamAV hit on the weekly scan) or
    update (the catalogue offers a newer version on the app's track). A row never stops an app; it is
    what the attention view reports and what the re-check compares with to tell new from known."""
    __tablename__ = "appstore_watch"
    app_id: Mapped[str] = mapped_column(String(59), primary_key=True)
    kind: Mapped[str] = mapped_column(String(16), primary_key=True)
    detail: Mapped[dict] = mapped_column(JSON)
    since: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class RecheckRunRow(Base):
    """When each re-check last finished (daily, weekly), so a restart never repeats or skips one."""
    __tablename__ = "appstore_recheck_runs"
    job: Mapped[str] = mapped_column(String(16), primary_key=True)
    finished_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class CustomAppRow(Base):
    """A custom app: one Git repository an owner linked (PLG-GIT-01). The row is the app; its history is
    appstore_custom_revisions. current_revision is what the catalog serves (null: nothing passed yet);
    deployed_revision is what an approved install or update last put on the box."""
    __tablename__ = "appstore_custom_apps"
    app_id: Mapped[str] = mapped_column(String(59), primary_key=True)
    url: Mapped[str] = mapped_column(String(500))
    ref: Mapped[str] = mapped_column(String(100))
    added_by: Mapped[str] = mapped_column(String(200))
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    current_revision: Mapped[int | None] = mapped_column(Integer, nullable=True)
    deployed_revision: Mapped[int | None] = mapped_column(Integer, nullable=True)


class CustomRevisionRow(Base):
    __tablename__ = "appstore_custom_revisions"
    app_id: Mapped[str] = mapped_column(String(59), primary_key=True)
    revision: Mapped[int] = mapped_column(Integer, primary_key=True)
    commit: Mapped[str] = mapped_column(String(40))
    ref: Mapped[str] = mapped_column(String(100))
    version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    manifest_sha: Mapped[str] = mapped_column(String(64))
    scan_result: Mapped[str] = mapped_column(String(8))
    scan_checks: Mapped[dict] = mapped_column(JSON)
    scanned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    deployed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    action_id: Mapped[str | None] = mapped_column(String(36), nullable=True)


@dataclass(frozen=True)
class CustomApp:
    app_id: str
    url: str
    ref: str
    added_by: str
    added_at: datetime
    current_revision: int | None
    deployed_revision: int | None


@dataclass(frozen=True)
class CustomRevision:
    app_id: str
    revision: int
    commit: str
    ref: str
    version: str | None
    manifest_sha: str
    scan_result: str
    scan_checks: dict
    scanned_at: datetime
    created_by: str
    created_at: datetime
    deployed_at: datetime | None
    action_id: str | None


@dataclass(frozen=True)
class Source:
    id: str
    name: str
    url: str
    commit: str
    added_by: str
    added_at: datetime
    updated_at: datetime
    action_id: str | None


@dataclass(frozen=True)
class ImageScan:
    digest: str
    arch: str
    ref: str
    arch_digest: str
    result: str
    reason: str | None
    entry: dict
    scanner: str
    scanned_at: datetime


@dataclass(frozen=True)
class SourceScan:
    source_id: str
    commit: str
    app_id: str
    result: str
    checks: dict
    scanned_at: datetime


def _source(r: SourceRow) -> Source:
    return Source(r.id, r.name, r.url, r.commit, r.added_by, utc(r.added_at), utc(r.updated_at), r.action_id)


def _custom(r: CustomAppRow) -> CustomApp:
    return CustomApp(r.app_id, r.url, r.ref, r.added_by, utc(r.added_at), r.current_revision, r.deployed_revision)


def _revision(r: CustomRevisionRow) -> CustomRevision:
    return CustomRevision(r.app_id, r.revision, r.commit, r.ref, r.version, r.manifest_sha, r.scan_result,
                          dict(r.scan_checks), utc(r.scanned_at), r.created_by, utc(r.created_at),
                          utc(r.deployed_at) if r.deployed_at else None, r.action_id)


class AppStoreRepository(SqlRepository):
    # ---- desired state (Market 3.0 task 12) ---------------------------------------------------------
    @staticmethod
    def _desired(r: DesiredStateRow) -> Desired:
        return Desired(r.app_id, r.revision, r.version, tuple(r.digests or ()), r.target_node, r.settings_hash,
                       r.approval_id, r.risk, utc(r.updated_at))

    def get_desired(self, app_id: str) -> Desired | None:
        with self.db.session() as s:
            r = s.get(DesiredStateRow, app_id)
            return self._desired(r) if r else None

    def list_desired(self) -> dict[str, Desired]:
        with self.db.session() as s:
            return {r.app_id: self._desired(r) for r in s.scalars(select(DesiredStateRow))}

    def put_desired(self, app_id: str, *, version: str | None, digests: list[str], target_node: str | None,
                    settings_hash: str, approval_id: str | None, risk: str | None, now: datetime) -> Desired:
        """Write the approved state; the revision counts up from the row that was there."""
        with self.db.session.begin() as s:
            old = s.get(DesiredStateRow, app_id)
            row = {"revision": (old.revision if old else 0) + 1, "version": version, "digests": list(digests),
                   "target_node": target_node, "settings_hash": settings_hash, "approval_id": approval_id,
                   "risk": risk, "updated_at": now}
            s.execute(self.db.insert()(DesiredStateRow).values(app_id=app_id, **row)
                      .on_conflict_do_update(index_elements=[DesiredStateRow.app_id], set_=row))
        return self.get_desired(app_id)  # type: ignore[return-value]

    def delete_desired(self, app_id: str) -> None:
        with self.db.session.begin() as s:
            s.execute(delete(DesiredStateRow).where(DesiredStateRow.app_id == app_id))

    # ---- settings -------------------------------------------------------------------------------
    def get_settings(self, app_id: str) -> tuple[dict, str | None, datetime | None]:
        with self.db.session() as s:
            r = s.get(SettingsRow, app_id)
            return (dict(r.data), r.action_id, utc(r.updated_at)) if r else ({}, None, None)

    def set_settings(self, app_id: str, values: dict, action_id: str | None, now: datetime) -> None:
        row = {"data": values, "action_id": action_id, "updated_at": now}
        with self.db.session.begin() as s:
            s.execute(
                self.db.insert()(SettingsRow).values(app_id=app_id, **row)
                .on_conflict_do_update(index_elements=[SettingsRow.app_id], set_=row)
            )

    # ---- exposure -------------------------------------------------------------------------------
    def get_exposure(self, app_id: str) -> tuple[str, str | None, datetime | None]:
        with self.db.session() as s:
            r = s.get(ExposureRow, app_id)
            return (r.tier, r.action_id, utc(r.updated_at)) if r else ("private", None, None)

    def set_exposure(self, app_id: str, tier: str, action_id: str | None, now: datetime) -> None:
        with self.db.session.begin() as s:
            if tier == "private" and action_id is None:
                s.execute(delete(ExposureRow).where(ExposureRow.app_id == app_id))
                return
            row = {"tier": tier, "action_id": action_id, "updated_at": now}
            s.execute(
                self.db.insert()(ExposureRow).values(app_id=app_id, **row)
                .on_conflict_do_update(index_elements=[ExposureRow.app_id], set_=row)
            )

    # ---- system apps switched off ------------------------------------------------------------------
    def disabled(self) -> dict[str, tuple[str, str | None, datetime]]:
        """app id -> (prior status, action id, when) for every switched-off system app."""
        with self.db.session() as s:
            return {r.app_id: (r.prior_status, r.action_id, utc(r.disabled_at))
                    for r in s.scalars(select(SystemDisabledRow))}

    def set_disabled(self, app_id: str, prior_status: str, action_id: str | None, now: datetime) -> None:
        row = {"prior_status": prior_status, "action_id": action_id, "disabled_at": now}
        with self.db.session.begin() as s:
            s.execute(
                self.db.insert()(SystemDisabledRow).values(app_id=app_id, **row)
                .on_conflict_do_update(index_elements=[SystemDisabledRow.app_id], set_=row)
            )

    def clear_disabled(self, app_id: str) -> None:
        with self.db.session.begin() as s:
            s.execute(delete(SystemDisabledRow).where(SystemDisabledRow.app_id == app_id))

    # ---- sources --------------------------------------------------------------------------------
    def list_sources(self) -> list[Source]:
        with self.db.session() as s:
            return [_source(r) for r in s.scalars(select(SourceRow).order_by(SourceRow.name))]

    def get_source(self, source_id: str) -> Source | None:
        with self.db.session() as s:
            r = s.get(SourceRow, source_id)
            return _source(r) if r else None

    def source_by_name(self, name: str) -> Source | None:
        with self.db.session() as s:
            r = s.scalars(select(SourceRow).where(SourceRow.name == name)).first()
            return _source(r) if r else None

    def add_source(self, src: Source) -> bool:
        """Insert; False when the name is already taken (a concurrent source.add won)."""
        with self.db.session.begin() as s:
            res = s.execute(
                self.db.insert()(SourceRow).values(
                    id=src.id, name=src.name, url=src.url, commit=src.commit, added_by=src.added_by,
                    added_at=src.added_at, updated_at=src.updated_at, action_id=src.action_id,
                ).on_conflict_do_nothing().returning(SourceRow.id)
            )
            return res.first() is not None

    def move_source(self, source_id: str, commit: str, action_id: str, now: datetime) -> None:
        with self.db.session.begin() as s:
            r = s.get(SourceRow, source_id)
            if r is not None:
                r.commit, r.action_id, r.updated_at = commit, action_id, now

    def remove_source(self, source_id: str) -> None:
        with self.db.session.begin() as s:
            s.execute(delete(SourceScanRow).where(SourceScanRow.source_id == source_id))
            s.execute(delete(SourceRow).where(SourceRow.id == source_id))

    # ---- on-box scan records --------------------------------------------------------------------
    def put_scan(self, scan: SourceScan) -> None:
        row = {"result": scan.result, "checks": scan.checks, "scanned_at": scan.scanned_at}
        with self.db.session.begin() as s:
            s.execute(
                self.db.insert()(SourceScanRow)
                .values(source_id=scan.source_id, commit=scan.commit, app_id=scan.app_id, **row)
                .on_conflict_do_update(
                    index_elements=[SourceScanRow.source_id, SourceScanRow.commit, SourceScanRow.app_id], set_=row,
                )
            )

    def scans_for(self, source_id: str, commit: str) -> dict[str, SourceScan]:
        with self.db.session() as s:
            rows = s.scalars(
                select(SourceScanRow).where(SourceScanRow.source_id == source_id, SourceScanRow.commit == commit)
            )
            return {
                r.app_id: SourceScan(r.source_id, r.commit, r.app_id, r.result, dict(r.checks), utc(r.scanned_at))
                for r in rows
            }

    # ---- box scans per image digest (Market 3.0 task 3) -------------------------------------------
    def put_image_scan(self, scan: ImageScan, sbom: bytes | None) -> None:
        row = {"ref": scan.ref, "arch_digest": scan.arch_digest, "result": scan.result, "reason": scan.reason,
               "entry": scan.entry, "sbom": sbom, "scanner": scan.scanner, "scanned_at": scan.scanned_at}
        with self.db.session.begin() as s:
            s.execute(
                self.db.insert()(ImageScanRow).values(digest=scan.digest, arch=scan.arch, **row)
                .on_conflict_do_update(index_elements=[ImageScanRow.digest, ImageScanRow.arch], set_=row)
            )

    def image_scans(self) -> dict[tuple[str, str], ImageScan]:
        """Every row without its SBOM (read often, so the large column stays in the database)."""
        with self.db.session() as s:
            return {(r.digest, r.arch): ImageScan(r.digest, r.arch, r.ref, r.arch_digest, r.result, r.reason,
                                                  dict(r.entry or {}), r.scanner, utc(r.scanned_at))
                    for r in s.scalars(select(ImageScanRow).options(defer(ImageScanRow.sbom)))}

    def image_sbom(self, digest: str, arch: str) -> bytes | None:
        with self.db.session() as s:
            return s.scalar(select(ImageScanRow.sbom).where(ImageScanRow.digest == digest, ImageScanRow.arch == arch))

    # ---- the daily and weekly re-check (Market 3.0 task 8) ------------------------------------------
    def watch(self) -> dict[tuple[str, str], tuple[dict, datetime]]:
        with self.db.session() as s:
            return {(r.app_id, r.kind): (dict(r.detail), utc(r.since)) for r in s.scalars(select(WatchRow))}

    def put_watch(self, app_id: str, kind: str, detail: dict, now: datetime) -> bool:
        """Insert or update; True when the row is new (the owner has not been told yet)."""
        with self.db.session.begin() as s:
            r = s.get(WatchRow, (app_id, kind))
            if r is None:
                s.add(WatchRow(app_id=app_id, kind=kind, detail=detail, since=now))
                return True
            r.detail = detail
            return False

    def clear_watch(self, app_id: str, kind: str) -> bool:
        with self.db.session.begin() as s:
            return s.execute(delete(WatchRow).where(WatchRow.app_id == app_id, WatchRow.kind == kind)).rowcount > 0

    def last_run(self, job: str) -> datetime | None:
        with self.db.session() as s:
            r = s.get(RecheckRunRow, job)
            return utc(r.finished_at) if r else None

    def set_run(self, job: str, now: datetime) -> None:
        row = {"finished_at": now}
        with self.db.session.begin() as s:
            s.execute(self.db.insert()(RecheckRunRow).values(job=job, **row)
                      .on_conflict_do_update(index_elements=[RecheckRunRow.job], set_=row))

    # ---- custom apps (PLG-GIT-01) -----------------------------------------------------------------
    def list_custom(self) -> list[CustomApp]:
        with self.db.session() as s:
            return [_custom(r) for r in s.scalars(select(CustomAppRow).order_by(CustomAppRow.app_id))]

    def get_custom(self, app_id: str) -> CustomApp | None:
        with self.db.session() as s:
            r = s.get(CustomAppRow, app_id)
            return _custom(r) if r else None

    def custom_current(self) -> list[tuple[CustomApp, CustomRevision]]:
        """Every custom app with the revision the catalog serves (one query: the catalog loads often)."""
        with self.db.session() as s:
            rows = s.execute(
                select(CustomAppRow, CustomRevisionRow).join(
                    CustomRevisionRow, and_(CustomRevisionRow.app_id == CustomAppRow.app_id,
                                            CustomRevisionRow.revision == CustomAppRow.current_revision))
                .order_by(CustomAppRow.app_id))
            return [(_custom(a), _revision(r)) for a, r in rows]

    def custom_revisions(self, app_id: str) -> list[CustomRevision]:
        with self.db.session() as s:
            rows = s.scalars(select(CustomRevisionRow).where(CustomRevisionRow.app_id == app_id)
                             .order_by(CustomRevisionRow.revision))
            return [_revision(r) for r in rows]

    def add_custom_revision(self, app_id: str, url: str, ref: str, rev: CustomRevision, serve: bool) -> CustomRevision:
        """Record a revision under the next number; the app row is created by the first one. `serve`
        points the catalog at it (only a revision that passed its scan is served)."""
        with self.db.session.begin() as s:
            row = s.get(CustomAppRow, app_id)
            if row is None:
                row = CustomAppRow(app_id=app_id, url=url, ref=ref, added_by=rev.created_by, added_at=rev.created_at,
                                   current_revision=None, deployed_revision=None)
                s.add(row)
            top = s.scalar(select(func.max(CustomRevisionRow.revision)).where(CustomRevisionRow.app_id == app_id)) or 0
            n = top + 1
            s.add(CustomRevisionRow(
                app_id=app_id, revision=n, commit=rev.commit, ref=rev.ref, version=rev.version, manifest_sha=rev.manifest_sha,
                scan_result=rev.scan_result, scan_checks=rev.scan_checks, scanned_at=rev.scanned_at,
                created_by=rev.created_by, created_at=rev.created_at, deployed_at=None, action_id=None))
            row.ref = ref
            if serve:
                row.current_revision = n
            return CustomRevision(**{**rev.__dict__, "revision": n})

    def rescan_custom_revision(self, app_id: str, revision: int, result: str, checks: dict, now: datetime) -> None:
        with self.db.session.begin() as s:
            r = s.get(CustomRevisionRow, (app_id, revision))
            if r is not None:
                r.scan_result, r.scan_checks, r.scanned_at = result, checks, now

    def set_custom_current(self, app_id: str, revision: int) -> None:
        with self.db.session.begin() as s:
            r = s.get(CustomAppRow, app_id)
            if r is not None:
                r.current_revision = revision

    def mark_custom_deployed(self, app_id: str, revision: int, action_id: str | None, now: datetime) -> None:
        with self.db.session.begin() as s:
            r = s.get(CustomAppRow, app_id)
            rev = s.get(CustomRevisionRow, (app_id, revision))
            if r is not None and rev is not None:
                r.deployed_revision = revision
                rev.deployed_at, rev.action_id = now, action_id

    def remove_custom(self, app_id: str) -> None:
        with self.db.session.begin() as s:
            s.execute(delete(CustomRevisionRow).where(CustomRevisionRow.app_id == app_id))
            s.execute(delete(CustomAppRow).where(CustomAppRow.app_id == app_id))
