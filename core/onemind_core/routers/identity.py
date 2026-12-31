# SPDX-License-Identifier: Apache-2.0
"""Contract §12.6: sign-in, sessions, passkeys, users, API tokens, per-app sharing, /v1/me, and
§12.4 approve-options. Logic is in identity/service.py; docs/leap/core/IDENTITY.md explains it."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import Depends, FastAPI, Header, Request, Security
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.security import HTTPBearer
from pydantic import BaseModel, Field, SecretStr, field_validator, model_validator
from starlette.concurrency import run_in_threadpool

from .static import dashboard_index
from ..apimodels import Action
from ..auth import Principal
from ..context import Gateway
from ..errors import ApiError, error_responses
from ..guard import reads_body
from ..identity import IdentityService, ctx_of
from ..identity import email as account_email
from ..identity import remote_recovery
from ..identity.approver_keys import KeyKind
from ..identity.family_invites import FamilyInvites
from ..identity.screenlock import FACTOR_COOKIE, FACTOR_LIFETIME, IDLE_LEASE_PATH
from ..jsonbody import JsonBody
from ..permissions.remember import RememberChoice
from ..screenpeer import LOOPBACK_NAMES, from_box_screen, from_box_screen_program

SIGNIN_HTML = Path(__file__).resolve().parent.parent / "identity" / "signin.html"

ProofMethod = Literal["passkey", "password+totp"]
# D-045: approve-options also offers "password" (the account password alone, L1 tiers, at home; approvals only).
ApprovalMethod = Literal["passkey", "password+totp", "password"]
IdemHeader = Annotated[str | None, Header(alias="Idempotency-Key", min_length=1, max_length=200)]


class PasswordTotpProof(BaseModel):
    challenge: str = Field(max_length=128)
    password: str = Field(max_length=1024)
    totp: str = Field(max_length=12)


class PasswordProof(BaseModel):
    """D-045: the account password typed again for one approval, over approve-options' challenge."""

    challenge: str = Field(max_length=128)
    password: str = Field(max_length=1024)


class ApprovalOptionsBody(JsonBody):
    method: ApprovalMethod = "passkey"
    at_box: bool = False
    # Gateway permissions PR 12: ask for an "Approve and remember" challenge; the rule's hash is bound into it.
    remember: RememberChoice | None = None


class ApprovalChallenge(BaseModel):
    # Gateway permissions PR 12: the rule approve-and-remember would store, its hash (bound into the challenge),
    # the gateway-written summary and the level D-028 asks for it.
    remember: dict[str, Any] | None = None
    challenge: str
    action_sha256: str
    plan_sha256: str | None
    expires_at: str
    # #702: what a phone's approver key signs (UTF-8, ECDSA P-256 SHA-256) instead of a passkey assertion.
    device_payload: str
    publicKey: dict[str, Any]
    # D-028 / design 3.11: the level this approval needs, and whether the no-proven-key grace eased it
    # from L2 to L1. allowCredentials lists only the keys that meet it.
    required_level: Literal["L0", "L1", "L2", "L3"]
    grace: bool
    box_code_required: bool = Field(default=False, description="N-1 b: during the grace an L2 approval also needs "
                                    "the code the box's own screen now shows; send it as box_code")
    box_available: bool = Field(default=False, description="this home-network request can use the box's screen for L2")
    password_totp_available: bool = Field(default=False, description="this request can use a password and authenticator code")
    password_available: bool = Field(default=False, description="D-045: this request can be approved with the "
                                     "account password alone (no passkey or authenticator on the account, an L1 "
                                     "tier, on the home network); ask approve-options with method=password")
    decided_by: str = Field(description="the verification-table row that set the level")


Level = Literal["L0", "L1", "L2", "L3"]


class Passkey(BaseModel):
    credential_id: str
    label: str
    created_at: str
    last_used_at: str | None
    level: Level = Field(description="L1 Device check, L2 Proven key, L3 Biometric-only key")
    level_reason: str = Field(description="no_attestation | synced | model_not_trusted | chain_untrusted | "
                                          "not_biometric_capable | proven | legacy")
    explanation: str
    model: str | None = Field(description="the trusted model name, for a proven key")
    aaguid: str | None = Field(description="the authenticator model id (never identifies a person)")
    attestation: str | None
    device_bound: bool | None = Field(description="false for a passkey that syncs between devices")
    synced: bool | None


class PasskeyRegistered(BaseModel):
    credential_id: str
    label: str
    created_at: str
    level: Level
    level_reason: str
    explanation: str


class StepUpOptionsBody(JsonBody):
    op: str = Field(max_length=64, description="the owner route's operation id, e.g. users.update")
    target: str = Field(default="", max_length=200, description="its path id (user id, app id, ...), or empty")
    body: dict[str, Any] = Field(default_factory=dict,
                                 description="the request body with every field (defaults filled in)")
    at_box: bool = Field(default=False, description="when the step-up allows it (details box: alt, e.g. revoking a "
                         "lost last proven key): confirm with L1 plus the code on the box's own screen")
    method: ApprovalMethod = Field(default="passkey", description="D-046: password (owner under password_bootstrap)")


class StepUpOptions(BaseModel):
    challenge_id: str
    challenge: str
    expires_at: str
    required_level: Level = Field(description="the level the sign-in proof must meet before the box code is added")
    grace: bool
    box_code_required: bool = Field(description="D-028 / N-1 b: the box's own screen now shows a code; send it "
                                    "as box_code with the assertion")
    publicKey: dict[str, Any]


class StepUpBody(BaseModel):
    credential: dict[str, Any] | None = None
    password_totp: PasswordTotpProof | None = None
    password: PasswordProof | None = None  # D-046: an owner under password_bootstrap
    box_code: str | None = Field(default=None, max_length=12, description="the code on the box's own screen")


class StepUpGrant(BaseModel):
    step_up: str = Field(description="send as the OneMind-Step-Up header on the change, once, within 2 minutes")
    expires_at: str
    level: Level


class VerificationRow(BaseModel):
    key: str
    label: str
    default: Level
    current: Level
    minimum: Level
    maximum: Level
    strict: bool = Field(description="never eased while the household has no proven key")


class VerificationType(BaseModel):
    key: str
    current: Level
    minimum: Level
    maximum: Level


class VerificationTable(BaseModel):
    rows: list[VerificationRow]
    types: list[VerificationType] = Field(description="per-action-type opt-ins above their tier (type:<action>)")
    household_level: Level | None = Field(description="the strongest key any owner holds")
    grace: bool = Field(description="no owner has had a proven key yet, so L2 rows accept L1 plus the code on the box's "
                        "own screen (not strict rows)")
    recovery_needed: bool = Field(description="a proven key existed and none is left: L2 rows wait for a recovery "
                                  "path (an owner at the box can enrol a new key); the grace never returns")
    box_confirm: bool = Field(description="this install has a box screen that can show confirmation codes")


class TrustedModel(BaseModel):
    aaguid: str
    name: str
    user_verification: list[str]
    biometric: bool
    roots: int
    source: Literal["shipped", "owner"]
    added_at: str | None


# The random id an app install keeps for itself (#715): My devices groups a phone's sign-ins, passkeys
# and push registrations by it, so a renamed phone stays one device and two phones with the same
# default name stay two.
INSTALL_ID = r"^[A-Za-z0-9_-]{16,64}$"


class LoginBody(BaseModel):
    username: str | None = Field(default=None, max_length=64)
    password: str | None = Field(default=None, max_length=1024)
    totp: str | None = Field(default=None, max_length=12)
    passkey: dict[str, Any] | None = None
    # browser → HttpOnly cookie + CSRF token; cli/app → bearer access + refresh token
    client: Literal["browser", "cli", "app"] = "browser"
    client_name: str | None = Field(default=None, max_length=200)
    install_id: str | None = Field(default=None, pattern=INSTALL_ID)


class ScreenUnlockBody(BaseModel):
    password: str = Field(min_length=1, max_length=1024, description="the password of an owner, or of the person whose box screen session is locked")
    # WO-72: who is signing in. At most one of the two; with neither, the password is tried for everyone who may open the screen.
    person_id: str | None = Field(default=None, min_length=1, max_length=40, description="an id from GET /v1/auth/screen/people: only this person's password is checked")
    username: str | None = Field(default=None, min_length=1, max_length=64, description="a typed sign-in name: only this person's password is checked")
    completed_end: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$",
                                     description="the local native helper's verified desktop cleanup receipt")
    lock_request: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$",
                                     description="the box's own lock: the id of the lock request that this password answers; it gives no access")

    @model_validator(mode="after")
    def _one_person(self):
        if self.person_id is not None and self.username is not None:
            raise ValueError("give person_id or username, not both")
        return self


class ScreenPerson(BaseModel):
    id: str = Field(description="what POST /v1/auth/screen/unlock takes as person_id")
    name: str


class DesktopUnlockBody(ScreenUnlockBody):
    resume_profile: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")
    next_profile: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")
    replace_person_id: str | None = Field(default=None, max_length=40)


class DesktopRestartBody(BaseModel):
    nonce: str = Field(pattern=r"^[0-9a-f]{32}$")


class DesktopIdleBody(JsonBody):
    minutes: Literal[0, 5, 15, 60]
    arrival: bool = False


class DesktopIdleActive(JsonBody):
    profile: str = Field(pattern=r"^[0-9a-f]{32}$")
    seconds: int = Field(ge=0, le=7200)
    covered: bool = False


class ScreenPeople(BaseModel):
    people: list[ScreenPerson] = Field(description="who could open the box's screen now, the person who used it last first")


class ScreenLockResult(BaseModel):
    locked_sessions: int = Field(description="screen sessions this locked (ones already locked are not counted)")
    lock_screen: bool = Field(description="false before anyone has a password: the screen then stays open, since nobody could unlock it")
    locked_at: str


class ScreenUnlockResult(BaseModel):
    unlocked_sessions: int
    person: str = Field(description="whose password unlocked the screen")


class SetupBody(BaseModel):
    username: str = Field(max_length=64)
    display_name: str | None = Field(default=None, max_length=100)
    password: str = Field(max_length=1024)
    challenge_id: str | None = Field(default=None, max_length=40)
    box_code: str | None = Field(default=None, max_length=12)
    email: str | None = Field(default=None, max_length=254)
    client: Literal["browser", "cli", "app"] = "browser"


class SetupStatus(BaseModel):
    state: Literal["unclaimed", "pending", "ready"]
    screen: bool


class BoxChallenge(BaseModel):
    challenge_id: str
    expires_at: str | None


class PasskeyRegisterOptions(BoxChallenge):
    publicKey: dict[str, Any]
    box_code_if_proven: bool


class SetupKit(BaseModel):
    recovery_code: str
    disk_recovery_key: str | None
    # The owner recovery key (backups/kit.py: 13 groups and dashes, the restic password) and its check group, when
    # setup minted the box's emergency kit; null when the box already had one. Shown once, on this page only.
    owner_key: str | None = None
    owner_key_check: str | None = None


class SetupFinishBody(JsonBody):
    saved: bool
    method: Literal["download", "print"]
    recovery_code: str = Field(max_length=128)
    disk_recovery_key: SecretStr | None = Field(
        default=None, min_length=1, max_length=128,
        description="The disk key from the saved kit, used if a reboot cleared the encrypted disk's RAM handoff",
    )


class RecoveryOptionsBody(BaseModel):
    username: str = Field(max_length=64)


class RecoveryResetBody(BaseModel):
    challenge_id: str = Field(max_length=40)
    box_code: str = Field(max_length=12)
    recovery_code: str = Field(max_length=128)
    new_password: str = Field(max_length=1024)


class RecoveryReset(BaseModel):
    recovery_code: str


class RemoteRecoveryBody(BaseModel):
    recovery_code: str = Field(max_length=128)


class RemoteRecoveryStatus(BaseModel):
    state: Literal["none", "waiting", "ready"]
    available_at: str | None
    expires_at: str | None
    upgrade_kit_available: bool


class TotpSecret(BaseModel):
    secret: str
    otpauth_uri: str


class TotpSetup(BaseModel):
    one_time: TotpSecret


class EnrolBody(BaseModel):
    code: str = Field(max_length=200)
    username: str | None = Field(default=None, max_length=64)
    password: str = Field(max_length=1024)
    client: Literal["browser", "cli", "app"] = "browser"


class RefreshBody(BaseModel):
    refresh_token: str = Field(max_length=200)


class PasskeyRegisterBody(BaseModel):
    credential: dict[str, Any]
    label: str | None = Field(default=None, max_length=100)
    install_id: str | None = Field(default=None, pattern=INSTALL_ID)
    box_code: str | None = Field(default=None, max_length=12, description="N-1 b: the code on the box's own screen "
                                 "(register/options box_code_if_proven); an owner's proven key is added at the box "
                                 "unless the owner's own proven key vouched for it or a remote recovery "
                                 "completed (D-034)")


class ApproverKeyAttestation(BaseModel):
    """#1697: Android Key Attestation for a hardware-attested key."""

    format: Literal["android-key"]
    challenge: str = Field(max_length=128, description="The nonce from POST /v1/auth/approver-keys/attestation-challenge, "
                           "given to the Keystore as the attestation challenge.")
    chain: list[str] = Field(min_length=2, max_length=10, description="The key's certificate chain from the Android "
                             "Keystore, leaf first, each certificate DER base64url.")

    @field_validator("chain")
    @classmethod
    def _cert_size(cls, v: list[str]) -> list[str]:
        if any(len(c) > 11000 for c in v):
            raise ValueError("a certificate is too large")
        return v


class ApproverKeyBody(BaseModel):
    public_key: str = Field(max_length=400, description="P-256 SubjectPublicKeyInfo, DER, base64url.")
    label: str = Field(max_length=100, description="The phone this key lives on, e.g. 'Pixel 9'.")
    key_kind: KeyKind
    attestation: ApproverKeyAttestation | None = Field(default=None, description="Required with key_kind "
                                                       "hardware-attested, refused with any other kind.")


class AttestationChallenge(BaseModel):
    challenge: str = Field(description="base64url; single use, bound to this owner's session.")
    expires_at: str


class ApproverKey(BaseModel):
    key_id: str
    label: str
    key_kind: str
    fingerprint: str
    level: Literal["L1", "L2", "L3"] = Field(description="What enrolment proved (D-028): L2 or L3 only for a verified "
                                             "hardware attestation. Approvals still treat every approver key as L1 "
                                             "until the level is honoured there (#1706).")
    level_reason: str = Field(description="attested, attested_biometric_only, not_attested or software")
    security_level: str | None = Field(description="tee or strongbox, from the attestation; null when not attested")
    model: str | None = Field(description="The attested make and model, when the phone shares it")
    created_at: str
    last_used_at: str | None
    revoked_at: str | None


class RescueKitBody(BaseModel):
    kit_key: str = Field(min_length=8, max_length=256, json_schema_extra={"writeOnly": True})


class RescuePasswordBody(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=1024, json_schema_extra={"writeOnly": True})


class RescueVerifyBody(BaseModel):
    credential: dict[str, Any]


class PasswordBody(BaseModel):
    current_password: str = Field(max_length=1024)
    new_password: str = Field(max_length=1024)


class CodeBody(BaseModel):
    code: str = Field(max_length=12)


class TotpConfirmBody(CodeBody):
    recovery_codes: bool = Field(default=False, strict=True, description="#1735: answer 200 with a first set of single-use "
                                 "recovery codes, shown once (without it the answer stays 204, as before)")


class TotpRecoveryCodes(BaseModel):
    recovery_codes: list[str] = Field(description="Ten single-use codes, each standing in for one authenticator code "
                                      "when the phone with the app is lost. Shown once; a new set replaces the old.")


class EmailCodeBody(CodeBody):
    challenge_id: str = Field(max_length=40)


class PasswordOnlyBody(BaseModel):
    password: str = Field(max_length=1024)


class TotpSetupBody(BaseModel):
    password: str | None = Field(default=None, max_length=1024,
                                 description="your current password; asked when you have one (#1281)")


class SignInMethods(BaseModel):
    """How the signed-in person can sign in (Settings > Account and security). Facts only, no secret."""

    password: bool = Field(description="This person has a password (password sign-in works).")
    totp: bool = Field(description="An authenticator code is asked after the password. Optional; from outside the home, sign-in needs it or a passkey (D-034).")
    passkeys: int = Field(description="Passkeys this person has registered.")
    passkeys_active: bool = Field(description="An owner on this box has a passkey, so owner actions need a fresh passkey sign-in.")


class TotpSecret(BaseModel):
    secret: str = Field(description="Base32 secret for an authenticator app; shown once.")
    otpauth_uri: str = Field(description="The same secret as an otpauth:// link (what a QR code holds).")


class TotpSetup(BaseModel):
    one_time: TotpSecret


class MePatchBody(BaseModel):
    # Not length-limited tightly here: the service answers 422 with a reason, like the other identity routes.
    display_name: str | None = Field(default=None, max_length=1000)
    email: str | None = Field(default=None, max_length=254)


class Me(BaseModel):
    principal: dict[str, Any]
    display_name: str | None
    email: str | None
    email_verified: bool
    totp: bool
    totp_recovery_codes_left: int | None = Field(default=None, description="#1735: authenticator recovery codes left "
                                                 "(null without an authenticator)")
    setup_pending: bool
    token: dict[str, Any] | None
    session: dict[str, Any] | None
    passkeys: int
    scopes: list[str]
    capabilities: list[str]
    step_up: dict[str, Any]


class UserCreateBody(BaseModel):
    display_name: str = Field(max_length=100)
    role: str = Field(max_length=16)
    username: str | None = Field(default=None, max_length=64)


class UserPatchBody(BaseModel):
    display_name: str | None = Field(default=None, max_length=100)
    role: str | None = Field(default=None, max_length=16)


class TokenCreateBody(JsonBody):
    name: str = Field(max_length=100)
    # "self" or {kind: "agent", id: "agent:<name>"}. Go gets `any`: oapi-codegen would need its
    # runtime package for a union, and the Go SDK stays standard-library only (SDK.md §1).
    principal: Literal["self"] | dict[str, Any] = Field(
        default="self", json_schema_extra={"x-go-type": "any", "x-go-type-skip-optional-pointer": True})
    scopes: list[str] | None = Field(default=None, max_length=64)
    expires_in_days: int | None = None


class RotateBody(JsonBody):
    grace_s: int = 0


class UserInfo(BaseModel):
    """One person on this box, as `GET /v1/users` lists them for an owner (IdentityService.user_json)."""

    id: str
    username: str | None = None
    display_name: str
    role: str = Field(json_schema_extra={"x-onemind-open-enum": True})
    created_at: str | None = None
    last_seen_at: str | None = None
    disabled: bool
    enrolled: bool
    passkeys: int
    totp: bool


class InviteSecret(BaseModel):
    enrolment_code: str
    enrolment_url: str
    expires_at: str | None


class UserInvite(UserInfo):
    one_time: InviteSecret


class AccessPerson(BaseModel):
    id: str
    display_name: str | None = None


class AppAccess(BaseModel):
    """Who can open an app (contract §12.6). An owner sees everyone; anyone else sees only their own part and
    `allowed`. `owner` is always among the roles."""

    app_id: str
    roles: list[str]
    people: list[AccessPerson]
    auth: Literal["onemind", "app"]
    allowed: bool | None = Field(default=None, description="non-owners only: whether you can open it")


class AccessBody(BaseModel):
    roles: list[str] = Field(default_factory=list, max_length=8)
    people: list[str] = Field(default_factory=list, max_length=500)
    auth: Literal["onemind", "app"] | None = None


# Route order in the app and in /openapi.json (routers/__init__.py).
ORDER = 260
# Names the bearer scheme in /openapi.json for routes added after the contract lint (#874). It never refuses by
# itself: gw.principal and the handler decide, and a session cookie works as on every other route.
_BEARER = HTTPBearer(scheme_name="bearer", auto_error=False, description="A gateway token or a signed-in session (contract §3)")
SIGNED_IN = [Security(_BEARER, scopes=["*"])]


def register(app: FastAPI, gw: Gateway) -> None:
    svc = IdentityService(gw)
    svc.gw_app_state = app.state  # approve and remember reads the automation service (PR 12)
    svc.builtin_roles = {entry.id: entry.roles for entry in app.state.builtin_apps.registry.values()
                         if entry.state != "existing"}
    gw.authenticators.append(svc.authenticate)
    gw.approval_guards.append(svc.approval_guard)
    gw.action_views.append(svc.action_view)
    gw.app_filters.append(svc.app_filter)
    gw.people_sources.append(svc.people)
    app.state.identity = svc
    svc.onboarding.backups = getattr(app.state, "backups", None)  # registered earlier (ORDER 200)
    svc.levels.register()
    invites = FamilyInvites(svc)
    principal = gw.principal
    cfg = svc.cfg

    def human_session(request: Request, p: Principal = Depends(principal)):
        ctx = ctx_of(request)
        if ctx is None or ctx.session is None:
            raise svc.deny(p, "use an account's sign-in and recovery settings", reason="session_required")
        return ctx

    def session_response(body: dict, status: int = 200, *, to_dashboard: bool = False) -> Response:
        cookies = body.pop("_cookies", None)
        headers = {"Cache-Control": "no-store"}
        resp = (RedirectResponse("/?kiosk=1&desktop=1", status_code=303, headers=headers) if to_dashboard
                else JSONResponse(status_code=status, content=body, headers=headers))
        if cookies:
            common = dict(max_age=cookies["max_age"], secure=cfg.cookie_secure, samesite="strict", path="/")
            resp.set_cookie(svc.cookie, cookies["session"], httponly=True, **common)
            # Readable by the page's own script so it can echo it in OneMind-CSRF; useless cross-site.
            resp.set_cookie(svc.csrf_cookie, cookies["csrf"], httponly=False, **common)
        return resp

    def start(request: Request, user, method: str, client: str, name: str | None, passkey: bool, status=200,
              install_id: str | None = None):
        body = svc.start_session(request, user, method, name, bearer=client != "browser", passkey=passkey,
                                 install_id=install_id)
        return session_response(body, status)

    R = error_responses
    # ---- sign-in (no principal) ----------------------------------------------------------------------
    @app.get("/v1/auth/setup/status", operation_id="auth.setup.status", tags=["auth"], response_model=SetupStatus)
    def setup_status():
        return svc.onboarding.status()

    @app.post("/v1/auth/setup/options", operation_id="auth.setup.options", tags=["auth"], response_model=BoxChallenge,
              responses=R(403, 409, 429, 503))
    def setup_options(request: Request):
        return svc.onboarding.setup_options(request)

    @app.post("/v1/auth/setup", operation_id="auth.setup", tags=["auth"], status_code=201, responses=R(401, 403, 409, 422, 429))
    def setup(body: SetupBody, request: Request):
        """Claim an unclaimed box with its screen code. A headless install uses its install credential."""
        token = request.headers.get("authorization", "").partition(" ")[2].strip()
        user = svc.onboarding.setup(request, token, body.challenge_id, body.box_code, body.username,
                                    body.display_name or body.username, body.password, body.email)
        return start(request, user, "setup", body.client, None, passkey=False, status=201)

    @app.post("/v1/auth/setup/kit", operation_id="auth.setup.kit", tags=["auth"], response_model=SetupKit,
             responses=R(401, 403, 409, 503), openapi_extra={"security": [{"bearer": ["*"]}]})
    def setup_kit(response: Response, legacy_upgrade: bool = False, ctx=Depends(human_session)):
        response.headers["Cache-Control"] = "no-store"
        if legacy_upgrade:
            return remote_recovery.upgrade_kit(svc, ctx)
        return svc.onboarding.kit(ctx)

    @app.post("/v1/auth/setup/finish", operation_id="auth.setup.finish", tags=["auth"], status_code=204,
              responses=R(401, 403, 409, 422, 503), openapi_extra={"security": [{"bearer": ["*"]}]})
    def setup_finish(body: SetupFinishBody, request: Request, p: Principal = Depends(principal)):
        saved_disk_key = body.disk_recovery_key.get_secret_value() if body.disk_recovery_key else None
        svc.onboarding.finish(human_session(request, p), body.saved, body.method, body.recovery_code, saved_disk_key)
        return Response(status_code=204)

    @app.post("/v1/auth/recovery/options", operation_id="auth.recovery.options", tags=["auth"], response_model=BoxChallenge,
              responses=R(403, 409, 422, 429, 503))
    def recovery_options(body: RecoveryOptionsBody, request: Request):
        return svc.onboarding.recovery_options(request, body.username)

    @app.post("/v1/auth/recovery/reset", operation_id="auth.recovery.reset", tags=["auth"], response_model=RecoveryReset,
              responses=R(401, 403, 422, 429))
    def recovery_reset(body: RecoveryResetBody, request: Request, response: Response):
        response.headers["Cache-Control"] = "no-store"
        return svc.onboarding.reset(request, body.challenge_id, body.box_code, body.recovery_code, body.new_password)

    @app.get("/v1/auth/recovery/remote", operation_id="auth.recovery.remote.status", tags=["auth"],
             response_model=RemoteRecoveryStatus, responses=R(401, 403), openapi_extra={"security": [{"bearer": ["*"]}]})
    def remote_recovery_status(ctx=Depends(human_session)):
        return remote_recovery.status(svc, ctx)

    @app.post("/v1/auth/recovery/remote", operation_id="auth.recovery.remote.start", tags=["auth"],
              response_model=RemoteRecoveryStatus, responses=R(401, 403, 422, 429),
              openapi_extra={"security": [{"bearer": ["*"]}]})
    def remote_recovery_start(body: RemoteRecoveryBody, request: Request, ctx=Depends(human_session)):
        return remote_recovery.start(svc, request, ctx, body.recovery_code)

    @app.delete("/v1/auth/recovery/remote", operation_id="auth.recovery.remote.cancel", tags=["auth"], status_code=204,
                responses=R(401, 403), openapi_extra={"security": [{"bearer": ["*"]}]})
    def remote_recovery_cancel(ctx=Depends(human_session)):
        remote_recovery.cancel(svc, ctx)
        return Response(status_code=204)

    @app.post("/v1/auth/email/options", operation_id="auth.email.options", tags=["auth"], response_model=BoxChallenge,
              responses=R(401, 403, 409, 429, 503), openapi_extra={"security": [{"bearer": ["*"]}]})
    def email_options(ctx=Depends(human_session)):
        return account_email.send_code(svc, app.state.notify, ctx)

    @app.post("/v1/auth/email/verify", operation_id="auth.email.verify", tags=["auth"], status_code=204,
              responses=R(401, 403, 409, 422, 429), openapi_extra={"security": [{"bearer": ["*"]}]})
    def email_verify(body: EmailCodeBody, request: Request, ctx=Depends(human_session)):
        account_email.verify_code(svc, request, ctx, body.challenge_id, body.code)
        return Response(status_code=204)

    @app.post("/v1/auth/login/options", operation_id="auth.login_options", tags=["auth"], responses=R(429))
    def login_options(request: Request):
        return svc.login_options(request)

    @app.post("/v1/auth/login", operation_id="auth.login", tags=["auth"], responses=R(401, 422, 429))
    def login(body: LoginBody, request: Request):
        if body.passkey is not None:
            user = svc.login_passkey(request, body.passkey)
            return start(request, user, "passkey", body.client, body.client_name, passkey=True,
                         install_id=body.install_id)
        user = svc.login_password(request, body.username or "", body.password or "", body.totp)
        method = "password+totp" if user.totp_secret else "password"
        return start(request, user, method, body.client, body.client_name, passkey=False,
                     install_id=body.install_id)

    @app.post("/v1/auth/enrol", operation_id="auth.enrol", tags=["auth"], status_code=201, responses=R(401, 403, 409, 422, 429))
    def enrol(body: EnrolBody, request: Request):
        user = svc.enrol(request, body.code, body.username or "", body.password)
        return start(request, user, "enrolment", body.client, None, passkey=False, status=201)

    @app.post("/v1/auth/refresh", operation_id="auth.refresh", tags=["auth"], responses=R(401, 429))
    def refresh(body: RefreshBody, request: Request):
        return svc.refresh(request, body.refresh_token)

    # ---- the signed-in person ----------------------------------------------------------------------
    @app.post("/v1/auth/logout", operation_id="auth.logout", tags=["auth"], status_code=204, responses=R(401, 403, 409))
    def logout(request: Request, _: Principal = Depends(principal)):
        svc.logout(ctx_of(request))
        resp = Response(status_code=204)
        for name in (svc.cookie, svc.csrf_cookie):
            resp.delete_cookie(name, path="/", secure=cfg.cookie_secure, samesite="strict")
        return resp

    @app.post("/v1/auth/session/lock", operation_id="auth.session.lock", tags=["auth"], status_code=204,
              responses=R(401, 403, 409), openapi_extra={"security": [{"bearer": ["*"]}]})
    def session_lock(request: Request, _: Principal = Depends(principal)):
        """The signed-in page locks its own browser session (the session cookie and the OneMind-CSRF header). Every
        other route but signing out and the locks then answers 401 session_locked, until the person signs in again,
        which ends the locked session. A bearer sign-in has no page to lock: 409 not_a_browser_session."""
        svc.lock_session(ctx_of(request))
        return Response(status_code=204)

    # ---- the box screen's lock (worklist 60, identity/screenlock.py) ----------------------------------------
    @app.post("/v1/auth/screen/lock", operation_id="auth.screen.lock", tags=["auth"], response_model=ScreenLockResult,
              responses=R(401, 403))
    def screen_lock(request: Request) -> dict:
        """Lock the box's screen and every session signed in on it. The screen's own idle timer calls this over
        loopback with no credential (locking only ever takes access away); from anywhere else only an owner may."""
        at_box = svc._from_this_box(request)
        try:
            p: Principal | None = principal(request)
        except ApiError:
            if not at_box:
                raise
            p = None
        if not at_box and (p is None or not p.is_owner):
            raise svc.deny(p, "lock the box's screen")
        return svc.screen.lock(p, "screen" if at_box and p is None else "owner" if p is not None and p.is_owner else "person")

    @app.post("/v1/auth/screen/unlock", operation_id="auth.screen.unlock", tags=["auth"], response_model=ScreenUnlockResult,
              responses=R(401, 403, 409, 422, 429))
    def screen_unlock(body: ScreenUnlockBody, request: Request) -> dict:
        """At the box only (loopback, no proxy): the box's sign-in screen sends the chosen person or the typed name with
        the password, and only that person's password is checked; the fallback lock's PAM helper sends the password
        alone. The tracked desktop opens only for its signed-in person. To change people, use the native sign-in screen.
        403 owner_only: the password is right, but this person may not open the screen now. One limit for the whole screen;
        audited."""
        return svc.screen.unlock(request, body.password, body.person_id, body.username, completed_end=body.completed_end,
                                 lock_request=body.lock_request)

    # Private native desktop/Chromium protocol. The shared SDK has no caller for these endpoints.
    @app.post("/v1/auth/screen/handoff/unlock", include_in_schema=False)
    def desktop_unlock(body: DesktopUnlockBody, request: Request) -> Response:
        result = svc.screen.unlock(request, body.password, body.person_id, body.username, handoff=True,
                                   resume_profile=body.resume_profile, next_profile=body.next_profile,
                                   replace_person_id=body.replace_person_id, completed_end=body.completed_end,
                                   lock_request=body.lock_request)
        return JSONResponse(result, headers={"Cache-Control": "no-store"})

    @app.post("/v1/auth/screen/handoff/restart", include_in_schema=False)
    def desktop_restart(body: DesktopRestartBody, request: Request) -> Response:
        started = svc.screen.request_desktop_restart(request, body.nonce)
        return Response(status_code=204 if started else 208, headers={"Cache-Control": "no-store"})

    @app.get("/v1/auth/screen/handoff/state", include_in_schema=False)
    def desktop_state(request: Request) -> Response:
        return JSONResponse(svc.screen.handoff_state(request), headers={"Cache-Control": "no-store"})

    fallback_path = "/v1/auth/screen/handoff/fallback-lock"

    def require_fallback_page(request: Request) -> None:
        origin = request.headers.get("origin")
        own_origin = str(request.base_url).rstrip("/")
        if (not from_box_screen(request) or request.url.hostname not in LOOPBACK_NAMES
                or request.headers.get("sec-fetch-site") != "same-origin"
                or (origin != own_origin and (request.method != "GET" or origin is not None))):
            raise ApiError(404, "not_found", "no such resource")

    @app.get(fallback_path, include_in_schema=False)
    def desktop_fallback_status(request: Request) -> Response:
        require_fallback_page(request)
        with svc.screen.transition:
            if not svc.screen.desktop_fallback_pending():
                raise ApiError(404, "not_found", "no such resource")
        return Response(status_code=204, headers={"Cache-Control": "no-store"})

    @app.post(fallback_path, include_in_schema=False)
    def desktop_fallback_lock(request: Request) -> Response:
        require_fallback_page(request)
        with svc.screen.transition:
            if not svc.screen.desktop_fallback_pending():
                try:
                    principal(request)
                except ApiError:
                    raise ApiError(404, "not_found", "no such resource") from None
                ctx = ctx_of(request)
                if (ctx is None or ctx.session is None or ctx.session.id != svc.screen.seat_session
                        or ctx.session.locked_at or ctx.session.page_locked_at or not svc.screen.idle_lease_ms()):
                    raise ApiError(404, "not_found", "no such resource")
            svc.screen.lock(None, "dashboard_fallback")
        return Response(status_code=204, headers={"Cache-Control": "no-store"})

    @app.post("/v1/auth/screen/handoff/shown", include_in_schema=False)
    def desktop_shown(request: Request) -> Response:
        """The page on the box's own screen says that it can be seen, so the lock in front of it may open."""
        require_fallback_page(request)
        try:
            principal(request)    # the desktop's own sign-in; the code step has none yet, only its factor cookie
        except ApiError:
            session = None
        else:
            ctx = ctx_of(request)
            session = ctx.session if ctx else None
        svc.screen.page_shown(request, session)
        return Response(status_code=204, headers={"Cache-Control": "no-store"})

    @app.post(IDLE_LEASE_PATH, include_in_schema=False)
    def desktop_idle(body: DesktopIdleBody, request: Request) -> Response:
        if not from_box_screen(request) or request.url.hostname not in LOOPBACK_NAMES:
            raise ApiError(404, "not_found", "no such resource")
        principal(request)  # authenticates the cookie and CSRF without extending the session
        ctx = ctx_of(request)
        remaining, covered, fresh, active_seconds = svc.screen.desktop_idle_preference(
            request, ctx.session if ctx else None, body.minutes, body.arrival,
        )
        state = {"lease_ms": remaining, "covered": covered}
        if body.arrival:
            state["fresh"] = fresh
            if active_seconds:
                state["idle_seconds"] = active_seconds
        return JSONResponse(state, headers={"Cache-Control": "no-store"})

    @app.post("/v1/auth/screen/handoff/idle-active", include_in_schema=False)
    def desktop_idle_active(body: DesktopIdleActive, request: Request) -> Response:
        svc.screen.desktop_idle_active(request, body.profile, body.seconds, body.covered)
        return Response(status_code=204)

    async def handoff_body(request: Request, pattern: bytes, size: int) -> str:
        media_type = request.headers.get("content-type", "").partition(";")[0].strip()
        data = bytearray()
        if media_type == "application/x-www-form-urlencoded":
            async for part in request.stream():
                if len(data) + len(part) > size:
                    break
                data.extend(part)
                if not part:
                    match = re.fullmatch(pattern, data)
                    if match:
                        return match[1].decode("ascii")
        return ""

    @app.post("/v1/auth/screen/handoff/open", include_in_schema=False)
    @reads_body
    async def desktop_open(request: Request) -> Response:
        code = await handoff_body(request, rb"grant=([A-Za-z0-9_-]{43})", 49)
        await run_in_threadpool(svc.screen.handoff_opened, request, code)
        return Response(status_code=204, headers={"Cache-Control": "no-store"})

    @app.post("/v1/auth/screen/handoff/cleanup", include_in_schema=False)
    @reads_body
    async def desktop_cleanup(request: Request) -> Response:
        code = await handoff_body(request, rb"grant=([A-Za-z0-9_-]{43})", 49)
        await run_in_threadpool(svc.screen.handoff_cleanup, request, code)
        return Response(status_code=204, headers={"Cache-Control": "no-store"})

    @app.post("/v1/auth/screen/handoff/redeem", include_in_schema=False)
    @reads_body
    async def desktop_redeem(request: Request) -> Response:
        if not from_box_screen(request) or request.url.hostname not in LOOPBACK_NAMES:
            raise svc.screen.handoff_refused("not_box_window")
        # The new incognito app starts at the gated local file. No other page is a handoff entry point.
        if (request.headers.get("origin"), request.headers.get("sec-fetch-site"),
                request.headers.get("sec-fetch-mode"), request.headers.get("sec-fetch-dest")) != (
                    "null", "cross-site", "navigate", "document",
                ):
            svc.screen.handoff_refused("not_box_window")
            return RedirectResponse("/?kiosk=1", status_code=303, headers={"Cache-Control": "no-store"})
        code = await handoff_body(request, rb"grant=([A-Za-z0-9_-]{43})", 49)
        try:
            body = await run_in_threadpool(svc.screen.redeem_handoff, request, code)
        except ApiError:
            with svc.screen.transition:
                recovery = svc.screen.desktop_fallback_pending()
            path = "/?kiosk=1&desktop-fallback=1" if recovery else "/?kiosk=1"
            return RedirectResponse(path, status_code=303, headers={"Cache-Control": "no-store"})
        challenge = body.pop("factor_challenge", None)
        if challenge:
            response = RedirectResponse("/?screen-factor=1&kiosk=1", status_code=303, headers={"Cache-Control": "no-store"})
            response.set_cookie(FACTOR_COOKIE, challenge, max_age=int(FACTOR_LIFETIME.total_seconds()),
                                secure=True, httponly=True, samesite="strict", path="/")
            return response
        return session_response(body, to_dashboard=True)

    @app.post("/v1/auth/screen/handoff/factor", include_in_schema=False)
    @reads_body
    async def desktop_factor(request: Request) -> Response:
        code = await handoff_body(request, rb"code=([0-9]{6})", 11)
        body = await run_in_threadpool(svc.screen.complete_factor, request, code)
        response = session_response(body, to_dashboard=True)
        response.delete_cookie(FACTOR_COOKIE, path="/", secure=True, httponly=True, samesite="strict")
        return response

    @app.get("/v1/auth/screen/people", operation_id="auth.screen.people", tags=["auth"], response_model=ScreenPeople,
             responses=R(404))
    def screen_people(request: Request):
        """The names on the box's own sign-in screen (WO-72): only the people who could open the screen now. Answers
        only a program of that screen's own account, over loopback; everyone else (the home network, apps, other local
        accounts, and web pages in the box's own browser) gets the same 404 as for an address that does not exist."""
        if not from_box_screen_program(request):
            raise ApiError(404, "not_found", "no such resource")  # word for word errors.py's answer to an unknown path
        return JSONResponse({"people": svc.screen.people()}, headers={"Cache-Control": "no-store"})

    @app.get("/v1/auth/sessions", operation_id="auth.sessions.list", tags=["auth"], responses=R(401, 403))
    def sessions(request: Request, p: Principal = Depends(principal)):
        return svc.list_sessions(ctx_of(request), p)

    @app.delete("/v1/auth/sessions/{session_id}", operation_id="auth.sessions.revoke", tags=["auth"], status_code=204, responses=R(401, 403, 404))
    def revoke_session(session_id: str, request: Request, p: Principal = Depends(principal)):
        svc.revoke_session(ctx_of(request), p, session_id)
        return Response(status_code=204)

    @app.post("/v1/auth/passkeys/register/options", operation_id="auth.passkeys.register_options", tags=["auth"],
              response_model=PasskeyRegisterOptions, responses=R(401, 403, 409))
    def passkey_options(request: Request, remote_recovery: bool = False, _: Principal = Depends(principal)):
        return svc.passkey_register_options(request, ctx_of(request), remote_recovery)

    @app.post("/v1/auth/passkeys/register", operation_id="auth.passkeys.register", tags=["auth"], status_code=201, response_model=PasskeyRegistered, responses=R(401, 403, 409, 422))
    def passkey_register(body: PasskeyRegisterBody, request: Request, _: Principal = Depends(principal)):
        return svc.passkey_register(request, ctx_of(request), body.credential, body.label, body.install_id,
                                    body.box_code)

    @app.get("/v1/auth/passkeys", operation_id="auth.passkeys.list", tags=["auth"], response_model=list[Passkey], responses=R(401, 403))
    def passkeys(request: Request, _: Principal = Depends(principal)):
        return svc.list_passkeys(ctx_of(request))

    @app.delete("/v1/auth/passkeys/{credential_id}", operation_id="auth.passkeys.delete", tags=["auth"], status_code=204, responses=R(401, 403, 404, 409))
    def passkey_delete(credential_id: str, request: Request, _: Principal = Depends(principal)):
        svc.delete_passkey(ctx_of(request), credential_id)
        return Response(status_code=204)

    # ---- verification levels (D-028, design 3.11) -----------------------------------------------------
    @app.post("/v1/auth/step-up/options", operation_id="auth.step_up.options", tags=["auth"], response_model=StepUpOptions, responses=R(401, 403, 409, 422), openapi_extra={"security": [{"bearer": ["*"]}]})
    def step_up_options(body: StepUpOptionsBody, request: Request, _: Principal = Depends(principal)):
        """A challenge for one change at the verification level required for it."""
        return svc.step_up_options(request, ctx_of(request), body.op, body.target, body.body, body.at_box, body.method)

    @app.post("/v1/auth/step-up", operation_id="auth.step_up.verify", tags=["auth"], response_model=StepUpGrant, responses=R(401, 403, 422), openapi_extra={"security": [{"bearer": ["*"]}]})
    def step_up_verify(body: StepUpBody, request: Request, _: Principal = Depends(principal)):
        return svc.step_up_verify(request, ctx_of(request), body.credential, body.box_code,
                                  body.password_totp.model_dump() if body.password_totp else None,
                                  body.password.model_dump() if body.password else None)

    @app.get("/v1/verification-requirements", operation_id="verification.requirements.get", tags=["auth"], response_model=VerificationTable, responses=R(401, 403), openapi_extra={"security": [{"bearer": ["actions:approve"]}]})
    def verification_requirements(p: Principal = Depends(principal)):
        """The level each kind of approval and change needs. Change a row by requesting
        verification.requirement.set (POST /v1/actions); an owner approves it at the table's own level."""
        if not p.is_owner:
            raise svc.deny(p, "read the verification table")
        return svc.levels.table()

    @app.get("/v1/auth/authenticator-allowlist", operation_id="auth.trusted_models.list", tags=["auth"], response_model=list[TrustedModel], responses=R(401, 403), openapi_extra={"security": [{"bearer": ["actions:approve"]}]})
    def trusted_models(p: Principal = Depends(principal)):
        """Key models that can be proven keys (L2). Add one by requesting authenticator.allowlist.add."""
        return svc.levels.list_models(p)

    @app.delete("/v1/auth/authenticator-allowlist/{aaguid}", operation_id="auth.trusted_models.remove", tags=["auth"], status_code=204, responses=R(401, 403, 404, 409), openapi_extra={"security": [{"bearer": ["actions:approve"]}]})
    def trusted_model_remove(aaguid: str, request: Request, p: Principal = Depends(principal)):
        """Stop trusting a model you added. Its keys drop to L1 at once; taking trust away needs no step-up,
        except for the model behind the household's last proven key (that key, or an owner at the box)."""
        svc.levels.remove_model(p, aaguid, ctx_of(request))
        return Response(status_code=204)

    # ---- device-bound approver keys (#702): the phone's biometric-gated signing key -------------------
    @app.post("/v1/auth/approver-keys", operation_id="auth.approver_keys.register", tags=["auth"], status_code=201, response_model=ApproverKey, responses=R(401, 403, 409, 422))
    def approver_key_register(body: ApproverKeyBody, request: Request, _: Principal = Depends(principal)):
        """An owner adds a phone's P-256 approver key; needs a passkey sign-in on this session in the last minutes."""
        return svc.register_approver_key(ctx_of(request), body.public_key, body.label, body.key_kind,
                                         body.attestation.model_dump() if body.attestation else None)

    @app.post("/v1/auth/approver-keys/attestation-challenge", operation_id="auth.approver_keys.attestation_challenge", tags=["auth"], response_model=AttestationChallenge, responses=R(401, 403, 429))
    def approver_key_attestation_challenge(request: Request, _: Principal = Depends(principal)):
        """#1697: a one-time nonce (2 minutes) for the phone to put into its new key's Android Key Attestation."""
        return svc.approver_attestation_challenge(ctx_of(request))

    @app.get("/v1/auth/approver-keys", operation_id="auth.approver_keys.list", tags=["auth"], response_model=list[ApproverKey], responses=R(401, 403))
    def approver_keys(request: Request, _: Principal = Depends(principal)):
        return svc.list_approver_keys(ctx_of(request))

    @app.delete("/v1/auth/approver-keys/{key_id}", operation_id="auth.approver_keys.revoke", tags=["auth"], status_code=204, responses=R(401, 403, 404))
    def approver_key_revoke(key_id: str, request: Request, _: Principal = Depends(principal)):
        svc.revoke_approver_key(ctx_of(request), key_id)
        return Response(status_code=204)

    @app.post("/v1/auth/password", operation_id="auth.password.change", tags=["auth"], status_code=204, responses=R(401, 403, 422, 429))
    def password(body: PasswordBody, request: Request, _: Principal = Depends(principal)):
        svc.change_password(request, ctx_of(request), body.current_password, body.new_password)
        return Response(status_code=204)

    @app.get("/v1/auth/methods", operation_id="auth.methods.get", tags=["auth"], response_model=SignInMethods,
             dependencies=SIGNED_IN, responses=R(401, 403))
    def sign_in_methods(request: Request, _: Principal = Depends(principal)):
        """Your own sign-in methods: password, authenticator code, passkeys. A household person only."""
        return svc.sign_in_methods(ctx_of(request))

    @app.post("/v1/auth/totp/setup", operation_id="auth.totp.setup", tags=["auth"], response_model=TotpSetup, responses=R(401, 403, 409, 422, 429))
    def totp_setup(request: Request, response: Response, body: TotpSetupBody | None = None,
                   _: Principal = Depends(principal)):
        """Start an authenticator: asks for your current password, and once the box has passkeys a step-up (#1281)."""
        response.headers["Cache-Control"] = "no-store"
        return svc.totp_setup(request, ctx_of(request), body.password if body else None)

    @app.post("/v1/auth/totp/confirm", operation_id="auth.totp.confirm", tags=["auth"], status_code=204,
              responses={**R(401, 403, 409, 422), 200: {"model": TotpRecoveryCodes,
                                                         "description": "with recovery_codes: the codes, shown once"}})
    def totp_confirm(body: TotpConfirmBody, request: Request, _: Principal = Depends(principal)):
        """Turn the authenticator on with the code it shows now. D-046: for an owner this ends password_bootstrap."""
        out = svc.totp_confirm(ctx_of(request), body.code, body.recovery_codes)
        if out is None:
            return Response(status_code=204)
        return JSONResponse(out, headers={"Cache-Control": "no-store"})

    @app.post("/v1/auth/totp/recovery-codes", operation_id="auth.totp.recovery_codes", tags=["auth"],
              response_model=TotpRecoveryCodes, dependencies=SIGNED_IN, responses=R(401, 403, 409, 429))
    def totp_recovery_codes(body: PasswordOnlyBody, request: Request, response: Response,
                            _: Principal = Depends(principal)):
        """#1735: a new set of authenticator recovery codes (the old set stops working). Home network, password."""
        response.headers["Cache-Control"] = "no-store"
        return svc.totp_recovery_codes(request, ctx_of(request), body.password)

    @app.post("/v1/auth/totp/disable", operation_id="auth.totp.disable", tags=["auth"], status_code=204, responses=R(401, 403, 429))
    def totp_disable(body: PasswordOnlyBody, request: Request, _: Principal = Depends(principal)):
        svc.totp_disable(request, ctx_of(request), body.password)
        return Response(status_code=204)

    @app.get("/v1/me", operation_id="me.get", tags=["auth"], response_model=Me, responses=R(401, 403))
    def me(request: Request, p: Principal = Depends(principal)):
        return svc.me(request, p)

    @app.patch("/v1/me", operation_id="me.update", tags=["auth"], responses=R(401, 403, 422))
    def update_me(body: MePatchBody, request: Request, p: Principal = Depends(principal)):
        """Set or clear your own display name and optional contact email."""
        return svc.update_profile(request, p, body.model_dump(exclude_unset=True))

    # ---- users (owner) -------------------------------------------------------------------------------
    # The schema documents the answer for the SDK; the route still returns the service's dicts unchanged.
    @app.get("/v1/users", operation_id="users.list", tags=["users"], responses={200: {"model": list[UserInfo]}, **R(401, 403)})
    def users(p: Principal = Depends(principal)):
        return svc.list_users(p)

    @app.post("/v1/users", operation_id="users.create", tags=["users"], status_code=201,
              response_model=UserInvite, responses=R(401, 403, 409, 422))
    def create_user(body: UserCreateBody, request: Request, response: Response, p: Principal = Depends(principal)):
        response.headers["Cache-Control"] = "no-store"
        return svc.create_user(request, ctx_of(request), p, body.display_name, body.role, body.username)

    @app.post("/v1/users/invites", operation_id="users.invite", tags=["users"], status_code=202, response_model=Action,
              responses=R(401, 403, 409, 422), openapi_extra={"security": [{"bearer": ["users:admin"]}]})
    def invite_user(body: UserCreateBody, response: Response, ctx=Depends(human_session), idem: IdemHeader = None):
        action = invites.request_invite(ctx, body.model_dump(), idem)
        response.headers["Location"] = f"/v1/actions/{action['id']}"
        return action

    @app.post("/v1/users/{user_id}/invite", operation_id="users.reinvite", tags=["users"], status_code=202,
              response_model=Action, responses=R(401, 403, 404, 409, 422),
              openapi_extra={"security": [{"bearer": ["users:admin"]}]})
    def reinvite_user(user_id: str, response: Response, ctx=Depends(human_session), idem: IdemHeader = None):
        action = invites.request_replacement(ctx, user_id, idem)
        response.headers["Location"] = f"/v1/actions/{action['id']}"
        return action

    @app.post("/v1/users/invites/{action_id}/claim", operation_id="users.invites.claim", tags=["users"],
              response_model=UserInvite, responses=R(401, 403, 409),
              openapi_extra={"security": [{"bearer": ["users:admin"]}]})
    def claim_invite(action_id: str, request: Request, response: Response, ctx=Depends(human_session)):
        response.headers["Cache-Control"] = "no-store"
        return invites.claim(request, ctx, action_id)

    @app.patch("/v1/users/{user_id}", operation_id="users.update", tags=["users"], responses=R(401, 403, 404, 409, 422))
    def update_user(user_id: str, body: UserPatchBody, request: Request, p: Principal = Depends(principal)):
        return svc.update_user(ctx_of(request), p, user_id, body.display_name, body.role)

    @app.post("/v1/users/{user_id}/disable", operation_id="users.disable", tags=["users"], responses=R(401, 403, 404, 409))
    def disable_user(user_id: str, p: Principal = Depends(principal)):
        return svc.disable_user(p, user_id)

    # ---- API tokens (H-09) ---------------------------------------------------------------------------
    @app.get("/v1/tokens", operation_id="tokens.list", tags=["tokens"], responses=R(401, 403))
    def tokens(request: Request, p: Principal = Depends(principal)):
        return svc.list_tokens(ctx_of(request), p)

    @app.post("/v1/tokens", operation_id="tokens.create", tags=["tokens"], status_code=201, responses=R(401, 403, 422))
    def create_token(body: TokenCreateBody, request: Request, p: Principal = Depends(principal)):
        return svc.create_token(ctx_of(request), p, body.name, body.principal, body.scopes, body.expires_in_days)

    @app.post("/v1/tokens/{token_id}/rotate", operation_id="tokens.rotate", tags=["tokens"], status_code=201, responses=R(401, 403, 404, 409, 422))
    def rotate_token(token_id: str, request: Request, body: RotateBody | None = None, p: Principal = Depends(principal)):
        return svc.rotate_token(ctx_of(request), p, token_id, body.grace_s if body else 0)

    @app.delete("/v1/tokens/{token_id}", operation_id="tokens.revoke", tags=["tokens"], status_code=204, responses=R(401, 403, 404))
    def revoke_token(token_id: str, request: Request, p: Principal = Depends(principal)):
        svc.revoke_token(ctx_of(request), p, token_id)
        return Response(status_code=204)

    # ---- per-app sharing -----------------------------------------------------------------------------
    # The schema documents the answer for the SDK; the route still returns the service's dict unchanged.
    @app.get("/v1/apps/{app_id}/access", operation_id="apps.access.get", tags=["apps"], responses={200: {"model": AppAccess}, **R(401, 403, 404)})
    def get_access(app_id: str, p: Principal = Depends(principal)):
        return svc.get_access(p, app_id)

    @app.put("/v1/apps/{app_id}/access", operation_id="apps.access.set", tags=["apps"], responses={200: {"model": AppAccess}, **R(401, 403, 404, 422)})
    def put_access(app_id: str, body: AccessBody, request: Request, p: Principal = Depends(principal)):
        return svc.put_access(ctx_of(request), p, app_id, body.roles, body.people, body.auth)

    # ---- approval step-up challenge (§12.4) ----------------------------------------------------------
    @app.post("/v1/actions/{action_id}/approve-options", operation_id="actions.approve_options", tags=["actions"], response_model=ApprovalChallenge, responses=R(401, 403, 404, 409))
    def approve_options(action_id: str, request: Request, body: ApprovalOptionsBody | None = None,
                        p: Principal = Depends(principal)):
        opts = body or ApprovalOptionsBody()
        return svc.approve_options(request, p, action_id, at_box=opts.at_box, method=opts.method, remember=opts.remember)

    # ---- rescue console step-up (D-014): called by the console on this box, never listed in the API ----
    @app.post("/v1/auth/rescue/options", include_in_schema=False)
    def rescue_options(request: Request, p: Principal = Depends(principal)):
        return svc.rescue_options(request, p)

    @app.post("/v1/auth/rescue/kit", include_in_schema=False)
    def rescue_kit(body: RescueKitBody, request: Request, p: Principal = Depends(principal)):
        return JSONResponse(svc.rescue_kit(request, p, body.kit_key), headers={"Cache-Control": "no-store"})

    @app.post("/v1/auth/rescue/password", include_in_schema=False)
    def rescue_password(body: RescuePasswordBody, request: Request, p: Principal = Depends(principal)):
        return JSONResponse(svc.rescue_password(request, p, body.username, body.password),
                            headers={"Cache-Control": "no-store"})

    @app.post("/v1/auth/rescue/verify", include_in_schema=False)
    def rescue_verify(body: RescueVerifyBody, request: Request, p: Principal = Depends(principal)):
        return svc.rescue_verify(request, p, body.credential)

    # ---- the sign-in address ---------------------------------------------------------------------------
    # The hub and the CLI hand out /signin and /signin#enrol=CODE. With a dashboard to serve they lead to its
    # sign-in page: a browser keeps the part after # across the redirect and never sends it here, so the hub
    # neither sees nor logs an invite code. The small page below stays for a hub without a dashboard.
    @app.get("/signin", include_in_schema=False)
    def signin_page():
        if dashboard_index(gw.settings) is not None:
            return RedirectResponse("/", status_code=302,
                                    headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})
        return HTMLResponse(SIGNIN_HTML.read_text(), headers={
            "Cache-Control": "no-cache",
            "Content-Security-Policy": "default-src 'none'; script-src 'self' 'unsafe-inline'; "
                                       "style-src 'unsafe-inline'; connect-src 'self'; form-action 'none'; "
                                       "frame-ancestors 'none'; base-uri 'none'",
            "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer"})
