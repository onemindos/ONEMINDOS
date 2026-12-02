# SPDX-License-Identifier: Apache-2.0
"""FAM-01: owner-managed family policy, intersected with existing app sharing."""
from __future__ import annotations

from datetime import date
from typing import Annotated, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import JSON, String, select
from sqlalchemy.orm import Mapped, mapped_column

from .context import Gateway
from .errors import ApiError
from .identity import ctx_of
from .identity.models import IdentityRepository, UserRow
from .jsonbody import JsonBody
from .ledger import Base
from .store import FeatureSchema

SCHEMA = FeatureSchema("family")
AppId = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9-]{0,62}$")]
Tag = Annotated[str, Field(min_length=1, max_length=64)]
# Roles that carry per-person limits and a birth date (age assurance, California AB 1043 from 2027).
AGE_ASSURED_ROLES = ("child", "teen")
# Starting age-rating limits (founder decision 2026-11-21: teens get a looser default than children).
# Only a first profile: the owner can edit or clear it, and an existing profile is never overwritten.
ROLE_PRESETS: dict[str, int] = {"child": 12, "teen": 16}


class Window(JsonBody):
    model_config = ConfigDict(extra="forbid")
    # JsonBody: JSON false is not day 0 and 3.0 is day 3 (api-fuzz; strict=True wrongly refused 3.0).
    days: list[Annotated[int, Field(ge=0, le=6)]] = Field(min_length=1, max_length=7, description="Monday=0; start day for overnight windows")
    start_minute: int = Field(ge=0, le=1439)
    end_minute: int = Field(ge=0, le=1440, description="Exclusive end; less than start means overnight")

    @model_validator(mode="after")
    def nonempty(self):
        if self.start_minute == self.end_minute:
            raise ValueError("window must have a nonzero duration")
        return self


class FamilyProfile(JsonBody):
    model_config = ConfigDict(extra="forbid")
    birth_date: date | None = Field(default=None, description="Private child or teen profile data; never included in audit events")
    allowed_apps: list[AppId] | None = Field(default=None, max_length=500, description="Null inherits sharing; empty denies all apps; never grants access")
    max_age_rating: int | None = Field(default=None, ge=0, le=21, description="Maximum app minimum-age rating; unclassified apps are blocked when set")
    blocked_tags: list[Tag] = Field(default_factory=list, max_length=100)
    timezone: str = Field(default="UTC", max_length=100)
    windows: list[Window] | None = Field(default=None, max_length=50, description="Null allows all times; empty denies all times; evaluated in timezone")

    @field_validator("timezone")
    @classmethod
    def valid_timezone(cls, value):
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError("unknown IANA timezone") from None
        return value


class AppClassification(JsonBody):
    model_config = ConfigDict(extra="forbid")
    min_age: int | None = Field(default=None, ge=0, le=21)  # JsonBody: false is not age 0
    tags: list[Tag] = Field(default_factory=list, max_length=100)


class FamilyEditorPerson(BaseModel):
    id: str
    display_name: str
    role: Literal["adult", "guest", "child", "teen"]
    disabled: bool
    profile: FamilyProfile


class FamilyEditorApp(BaseModel):
    id: str
    name: str
    classification: AppClassification
    manifest_min_age: int | None


class FamilyEditor(BaseModel):
    people: list[FamilyEditorPerson]
    apps: list[FamilyEditorApp]


class ProfileRow(Base):
    __tablename__ = "family_profiles"
    user_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    policy: Mapped[dict] = mapped_column(JSON)


class ClassificationRow(Base):
    __tablename__ = "family_app_classifications"
    app_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    policy: Mapped[dict] = mapped_column(JSON)


class FamilyService:
    def __init__(self, gw: Gateway, identity):
        self.gw, self.identity = gw, identity
        self.repo = IdentityRepository(gw.db)
        identity.role_hooks.append(self.apply_preset)

    def apply_preset(self, user_id, role, p):
        """Give a new child or teen the default age rating, unless a profile already exists."""
        rating = ROLE_PRESETS.get(role)
        if rating is None:
            return
        with self.repo.db.session.begin() as s:
            if s.get(ProfileRow, user_id) is not None:
                return
            s.add(ProfileRow(user_id=user_id, policy=FamilyProfile(max_age_rating=rating).model_dump(mode="json")))
        # No birth date or other profile data in the event, only the preset itself.
        self.identity.emit("family", "profile.preset_applied", {"user_id": user_id, "role": role, "max_age_rating": rating}, p)

    def target(self, p, user_id):
        self.identity._owner_only(p, "manage family controls")
        user = self.identity.user(user_id)
        if user is None:
            raise ApiError(404, "not_found", "no such user")
        return user

    def editor(self, p) -> FamilyEditor:
        self.identity._owner_only(p, "open the family controls editor")
        catalog = self.gw.catalog.load()
        with self.repo.db.session() as session:
            profiles = {row.user_id: row.policy for row in session.scalars(select(ProfileRow))}
            classifications = {row.app_id: row.policy for row in session.scalars(select(ClassificationRow))}
            people = session.scalars(select(UserRow).where(UserRow.role != "owner").order_by(UserRow.created_at, UserRow.id))
            members = [
                FamilyEditorPerson(id=u.id, display_name=u.profile_name or u.display_name, role=u.role, disabled=u.disabled,
                                   profile=FamilyProfile.model_validate(profiles.get(u.id, {})))
                for u in people
            ]
        apps = []
        for app_id, entry in sorted(catalog.items()):
            metadata = entry.manifest["metadata"]
            apps.append(FamilyEditorApp(
                id=app_id, name=metadata["name"], manifest_min_age=self.manifest_age_rating(metadata),
                classification=AppClassification.model_validate(classifications.get(app_id, {})),
            ))
        return FamilyEditor(people=members, apps=apps)

    def profile(self, p, user_id):
        self.target(p, user_id)
        row = self.repo.get(ProfileRow, user_id)
        return FamilyProfile.model_validate(row.policy) if row else FamilyProfile()

    def put_profile(self, ctx, p, user_id, policy):
        user = self.target(p, user_id)
        if user.role == "owner":
            raise ApiError(422, "conflict", "owners cannot be restricted")
        if policy.birth_date is not None and (user.role not in AGE_ASSURED_ROLES or policy.birth_date > self.gw.clock().date()):
            raise ApiError(422, "conflict", "birth date must be a nonfuture date on a child or teen profile")
        if policy.allowed_apps is not None and set(policy.allowed_apps) - self.gw.catalog.load().keys():
            raise ApiError(422, "conflict", "allowlist contains an unknown app")
        via = self.identity.require_step_up(ctx, p, "manage family controls")
        self.save(ProfileRow, user_id, policy)
        self.identity.emit("family", "profile.updated", {"user_id": user_id, "step_up": via}, p)
        return policy

    def classification(self, p, app_id):
        self.identity._owner_only(p, "manage app classifications")
        if app_id not in self.gw.catalog.load():
            raise ApiError(404, "not_found", "no such app")
        row = self.repo.get(ClassificationRow, app_id)
        return AppClassification.model_validate(row.policy) if row else AppClassification()

    def put_classification(self, ctx, p, app_id, policy):
        self.classification(p, app_id)
        via = self.identity.require_step_up(ctx, p, "manage app classifications")
        self.save(ClassificationRow, app_id, policy)
        self.identity.emit("family", "classification.updated", {"app_id": app_id, "step_up": via}, p)
        return policy

    def save(self, cls, key, policy):
        with self.repo.db.session.begin() as s:
            row = s.get(cls, key)
            data = policy.model_dump(mode="json")
            if row is None:
                field = "user_id" if cls is ProfileRow else "app_id"
                s.add(cls(**{field: key, "policy": data}))
            else:
                row.policy = data

    def catalog_age_rating(self, app_id):
        """The proposed minimum age in the app's manifest (metadata.age_rating), or None when it has none.

        It is only the default: an owner's own min_age for the app (PUT /v1/family/apps/{id}) wins.
        An app with neither stays hidden under a rating limit.
        """
        entry = self.gw.catalog.get(app_id)
        return self.manifest_age_rating(entry.manifest.get("metadata") or {}) if entry else None

    @staticmethod
    def manifest_age_rating(metadata: dict) -> int | None:
        rating = metadata.get("age_rating")
        return rating if isinstance(rating, int) and not isinstance(rating, bool) else None

    def app_filter(self, request, p, app_id):
        # An owned agent token must not bypass its person's sharing or family restrictions.
        ctx = ctx_of(request)
        if p.kind != "person":
            owner_id = ctx.token.owner_user_id if ctx and ctx.token else getattr(p, "owner_id", None)
            if owner_id is None:
                return True
            owner = self.identity.user(owner_id)
            if owner is None or owner.disabled:
                return False
            p = self.identity.principal_for(owner)
            if not self.identity.can_open(p, app_id):
                return False
        if p.is_owner:
            return True
        row = self.repo.get(ProfileRow, p.id)
        if row is None:
            return True
        policy = FamilyProfile.model_validate(row.policy)
        if policy.allowed_apps is not None and app_id not in policy.allowed_apps:
            return False
        classification = self.repo.get(ClassificationRow, app_id)
        labels = AppClassification.model_validate(classification.policy) if classification else AppClassification()
        if policy.max_age_rating is not None:
            min_age = labels.min_age if labels.min_age is not None else self.catalog_age_rating(app_id)
            if min_age is None or min_age > policy.max_age_rating:
                return False
        if {t.casefold() for t in policy.blocked_tags} & {t.casefold() for t in labels.tags}:
            return False
        if policy.windows is None:
            return True
        local = self.gw.clock().astimezone(ZoneInfo(policy.timezone))
        minute, day = local.hour * 60 + local.minute, local.weekday()
        for window in policy.windows:
            start, end = window.start_minute, window.end_minute
            if start < end:
                if day in window.days and start <= minute < end:
                    return True
            elif (day in window.days and minute >= start) or ((day - 1) % 7 in window.days and minute < end):
                return True
        return False
