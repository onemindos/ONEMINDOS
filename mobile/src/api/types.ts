// SPDX-License-Identifier: Apache-2.0
// Copied from dashboard/src/api/types.ts (feat/gwmcp, commit 951470f) so the phone app and the
// dashboard speak the same contract types. Keep the two in sync; mobile changes noted inline.
// Types for the proof-of-concept v0 contract (sdk/contracts/poc-v0.md).
// Section numbers below refer to that file.
import type { components } from '@onemind/sdk';

import type { StatusView as SdkStatusView } from '@onemind/sdk';

/** §2 `board` values. */
export type Board =
  | 'x86_64-efi'
  | 'arm64-efi'
  | 'rpi5'
  | 'jetson-orin'
  | 'vm'
  | 'vm-do'
  | 'unknown';

export type SecureBoot = 'enabled' | 'disabled' | 'unsupported' | 'unknown';

/** §2 node heartbeat, schema `onemind.node.status/v1`. */
export interface NodeHeartbeat {
  schema: 'onemind.node.status/v1';
  node_id: string;
  hostname: string;
  role: 'hub' | 'node';
  board: Board;
  arch: string;
  os: { id: string; version_id: string; pretty: string };
  kernel: string;
  cpu_model: string;
  cpus: number;
  mem_total_mb: number;
  mem_available_mb: number;
  disk_total_gb: number;
  disk_free_gb: number;
  tpm2: boolean;
  secure_boot: SecureBoot;
  k3s: { present: boolean; role: string | null; ready: boolean };
  rauc: { present: boolean; booted_slot: string | null; slots: unknown[] };
  gpu: { nvidia: boolean; model: string | null };
  uptime_s: number;
  agent_version: string;
  observed_at: string;
  /**
   * Mobile addition: OS update state, optional and additive (updater branch,
   * internal/heartbeat `update,omitempty`; not yet in contract §2). Absent on most nodes.
   */
  update?: NodeUpdate;
}

export interface NodeUpdate {
  channel: string;
  current_version: string;
  available_version: string | null;
  state: string;
  last_check: string | null;
  last_result: string;
}

/** §3 freshness computed by the gateway: stale after 30 s, offline after 120 s. */
export type NodeStatus = 'online' | 'stale' | 'offline';

/** §3 `GET /v1/nodes` item: heartbeat plus `status` and `last_seen`. */
export interface NodeRecord extends NodeHeartbeat {
  status: NodeStatus;
  last_seen: string;
}

/** §3 `GET /v1/instance`. */
export interface Instance {
  name: string;
  version: string;
  hub_node_id: string;
  /** §12.1 additions. */
  api?: { version: string; min_client?: string };
  features?: string[];
}

/** §9.3 `metadata.links`; the gateway passes only absolute http(s) URLs, else null. */
export interface AppLinks {
  docs: string | null;
  github: string | null;
  website: string | null;
  support: string | null;
}

/** §9.3 tier, set by the app CI gate; null when the manifest has none yet. */
export type AppTier = 'verified' | 'community' | 'blocked';

/** §11.1 scan record as summarised in the catalog (§11.4). */
export interface ScanSummary {
  scanned_at: string;
  result: 'pass' | 'fail';
}

/** §3 `GET /v1/apps` item, built from §4 `onemind.app.yaml`, plus the §11.4 fields. */
export interface CatalogApp {
  id: string;
  name: string;
  version: string;
  description: string;
  category: string;
  icon: string;
  license: string;
  source: string;
  archs: string[];
  requires: { gpu?: boolean; minMemoryMb?: number };
  web_port: number | null;
  installed: boolean;
  status: string;
  links: AppLinks;
  tier: AppTier | null;
  /** Last scan, or null when the app has never been scanned (or its record is unreadable). */
  scan: ScanSummary | null;
  /** FAM-01 minimum age when the hub classified the app; the hub already hides apps above a young person's limit. */
  min_age?: number | null;
}

/** §3 types the phone itself requests; §12.5 adds many more, which the phone shows but never invents. */
export type ActionType = 'app.install' | 'app.remove' | (string & {});

/** §12.40 lifecycle types the phone files. `app.delete_data` is left to the dashboard (destructive, confirm text). */
export const LIFECYCLE_TYPES = ['app.start', 'app.stop', 'app.restart', 'app.update', 'app.rollback', 'app.remove'] as const;
export type LifecycleType = (typeof LIFECYCLE_TYPES)[number];

/** §3 action states. */
export type ActionState =
  | 'requested'
  | 'awaiting_approval'
  | 'accepted'
  | 'dispatched'
  | 'succeeded'
  | 'failed'
  | 'outcome_unknown'
  | 'expired'
  | 'cancelled';

/** §3 kinds plus the §12.1 additions (`plugin`, `automation`, `node`). */
export type PrincipalKind = 'person' | 'agent' | 'plugin' | 'automation' | 'node';
/** §12.6 adds `child`; FAM-01 adds `teen` (between child and adult); unknown roles are treated as the least privileged. */
export type PrincipalRole = 'owner' | 'adult' | 'teen' | 'guest' | 'child' | 'agent';

/** §3 tokens map to principals `{id, kind, role}`. */
export interface Principal {
  id: string;
  kind: PrincipalKind;
  role: PrincipalRole;
}

/**
 * Mobile change: who requested or decided an action. The gateway stores
 * `requested_by` as `{id, kind}` only (core ledger), so `role` is optional here.
 */
export interface PrincipalRef {
  id: string;
  kind: PrincipalKind;
  role?: PrincipalRole;
}

/** §3 `POST /v1/actions` body. */
export interface ActionRequest {
  type: ActionType;
  /** §3 `{app_id}`; §12.5 types carry other params, shown to the owner exactly as stored. */
  params: { app_id?: string; [key: string]: unknown };
  idempotency_key: string;
  expires_at: string;
  /** §12.40: the plan the owner saw; the hub answers 409 `plan_changed` if the fresh plan differs. */
  plan_sha256?: string | null;
}

/**
 * Executor outcome attached to a finished action. Not named in §3; this is what
 * the wave-1 gateway returns (`{outcome, message, steps}`), see README "Known gaps".
 */
export interface ActionResult {
  outcome: string;
  message: string;
  steps?: unknown[];
}

/**
 * §3 action as returned by the gateway.
 * The contract names the request fields and the states but not the full response
 * shape. `requested_by`, `created_at` and `updated_at` are this dashboard's
 * expectation (see README "Known gaps"); every one is optional so the UI degrades
 * to "unknown" instead of crashing if the gateway names them differently.
 */
export interface Action extends ActionRequest {
  id: string;
  state: ActionState;
  /** Approve and remember: the standing rule this approval made (the hub's id). */
  remembered_policy?: string;
  requested_by?: PrincipalRef;
  created_at?: string;
  updated_at?: string;
  decided_by?: PrincipalRef | null;
  decided_at?: string | null;
  result?: ActionResult | null;
  // §12.4 additions, all optional for v0 gateways.
  risk?: Risk;
  /** Why the requester asked (≤ 500 chars). From an agent this is untrusted text. */
  reason?: string | null;
  target?: { kind: string; id: string; node_id?: string } | null;
  plan?: Plan | null;
  plan_sha256?: string | null;
  /** `person:<id>` or `policy:<id>@<rev>` (§12.1). */
  approved_by?: string | null;
  approved_via?: 'dashboard' | 'phone' | 'cli' | 'policy' | 'console' | null;
  /**
   * How the yes was given ('passkey' | 'token' | ...) from a §12.4 hub; the current gateway sends the
   * approval card object here instead (#723, found by contract.ts). Read the string form with a typeof check.
   */
  approval?: 'passkey' | 'token' | 'policy' | 'console' | ApprovalCard | null;
  hold?: { window_id: string; until: string } | null;
}

/** §12.3 risk classes. */
export type Risk = 'read' | 'write' | 'sensitive' | 'destructive' | 'actuate';

/** §12.4 plan, rendered by the gateway at request time; what the owner approves is this plan. */
export interface Plan {
  summary?: string;
  objects?: unknown[];
  images?: unknown[];
  volumes?: unknown[];
  nodes?: unknown[];
  warnings?: string[];
}

/** §12.4 `POST /v1/actions/{id}/approve-options`. `publicKey`/`rpId`/`allowCredentials` are optional extras (see lib/webauthn). */
export interface ApproveOptions {
  challenge: string;
  action_sha256: string;
  /** null when the action has no plan (the hub's identity module sends null, not ""). */
  plan_sha256: string | null;
  expires_at: string;
  /** #702: what an approval key signs (UTF-8). Absent on hubs without approver keys. */
  device_payload?: string;
  /** The hub's challenge record (login and passkey-register options carry it too). */
  challenge_id?: string;
  rpId?: string;
  allowCredentials?: Array<{ id: string; type: 'public-key'; transports?: string[] }>;
  userVerification?: 'required' | 'preferred' | 'discouraged';
  publicKey?: Partial<WebAuthnRequestOptions>;
  /** Approve and remember: the rule the hub would store, its words and the proof it takes (asked for with `remember`). */
  remember?: RememberOffer;
  /** D-045: the hub takes the account password alone for this approval (no passkey or authenticator, L1, at home). */
  password_available?: boolean;
}

/** What the person chose on the "Approve and remember" sheet; everything else is the hub's narrowest rule. */
export interface RememberChoice {
  lifetime?: '30d' | '90d' | '180d' | 'forever';
  lapse_unused?: boolean;
  per_day?: number;
  /** Open keys (F-25): details that may take any value; every other detail stays pinned, and a request with a detail this one lacked is never covered. */
  open?: string[];
  /** @deprecated the old name for `open`; the hub joins the two lists. */
  unpin?: string[];
  notify_after?: 'each' | 'digest' | 'silent';
}

/** approve-options' `remember`: written by the hub from the rule it bound into the challenge, never by the phone. */
export interface RememberOffer {
  rule: Record<string, unknown>;
  rule_sha256: string;
  summary: string;
  /** sha256 of `summary`: the phone key signs it, so the words shown are the words approved. */
  summary_sha256: string;
  required_level: string;
  /** Plain words: which proof the hub takes for this rule. */
  proof: string;
  /** Whether this phone's approval key may make this rule (the hub checks again); `why` when it may not. */
  phone_key: { allowed: boolean; why: string | null };
}

/** The assertion fields the gateway checks (§12.4 approve body `webauthn`). Base64url strings. */
export interface WebAuthnAssertion {
  id: string;
  clientDataJSON: string;
  authenticatorData: string;
  signature: string;
  userHandle?: string;
}

export interface WebAuthnAttestation {
  id: string;
  clientDataJSON: string;
  attestationObject: string;
  transports?: string[];
}

/** WebAuthn PublicKeyCredentialRequestOptions in JSON form (base64url binary fields). */
export interface WebAuthnRequestOptions {
  challenge: string;
  rpId: string;
  timeout?: number;
  allowCredentials?: Array<{ id: string; type: 'public-key'; transports?: string[] }>;
  userVerification?: 'required' | 'preferred' | 'discouraged';
}

/** WebAuthn PublicKeyCredentialCreationOptions in JSON form. */
export interface WebAuthnCreationOptions {
  challenge: string;
  rp: { id: string; name: string };
  user: { id: string; name: string; displayName: string };
  pubKeyCredParams: Array<{ type: 'public-key'; alg: number }>;
  timeout?: number;
  excludeCredentials?: Array<{ id: string; type: 'public-key'; transports?: string[] }>;
  authenticatorSelection?: {
    authenticatorAttachment?: 'platform' | 'cross-platform';
    residentKey?: 'discouraged' | 'preferred' | 'required';
    requireResidentKey?: boolean;
    userVerification?: 'discouraged' | 'preferred' | 'required';
  };
  attestation?: 'none' | 'indirect' | 'direct' | 'enterprise';
}

/** §12.4 approve body. */
export interface ApproveBody {
  plan_sha256?: string;
  webauthn?: WebAuthnAssertion;
  /** #173: the app id, typed by the owner, to accept a blocked or unknown licence class. */
  accept_licence?: string;
  /** #702: or this phone's approval key's signature over approve-options' `device_payload`. */
  device_signature?: DeviceSignature;
  /** #528: an install's owner-typed secrets, sealed on the phone to `GET /v1/secrets/public-key` (never a plain value). */
  sealed?: SealedInput;
  /** Approve and remember: the rule exactly as approve-options returned it; stored only if its hash was signed. */
  remember?: { rule: Record<string, unknown> };
  /** D-045: the account password typed for this one approval, over approve-options' challenge (method `password`). */
  password?: { challenge: string; password: string };
}

// #528 install secrets. Same shapes as ui/src/secrets/types.ts (the gateway's responses are untyped in the
// OpenAPI spec). None of them carries a secret value: values leave the phone only inside SealedInput.
export type SecretKind = 'api-key' | 'password' | 'token' | 'url';

/** One declared key and whether the box holds a value for it. */
export interface SecretKeyState {
  key: string;
  kind: SecretKind;
  description: string;
  required: boolean;
  /** owner: typed by the owner; generated: made by the box at install. */
  source: 'owner' | 'generated';
  set: boolean;
  version: number | null;
  updated_at: string | null;
}

/** `GET /v1/apps/{id}/secrets` */
export interface AppSecrets {
  app_id: string;
  secrets: Array<{ name: string; description: string; keys: SecretKeyState[] }>;
  /** "<secret>/<key>" of required keys without a value. */
  missing_required: string[];
  key_id: string;
}

/** `GET /v1/secrets/public-key` */
export interface SecretsPublicKey {
  alg: 'X25519';
  /** base64url, 32 bytes */
  key: string;
  key_id: string;
  sealed_alg: 'X25519-AES256GCM';
}

/** Contract §12.1 sealed input. */
export interface SealedInput {
  alg: 'X25519-AES256GCM';
  kid?: string;
  epk: string;
  ct: string;
}

/** `{ <secret name>: { <key>: <value> } }`: lives only in the form until it is sealed. */
export type SecretValues = Record<string, Record<string, string>>;

/** #702: an approval key's ECDSA P-256 SHA-256 signature (DER, base64url) over `device_payload`. */
export interface DeviceSignature {
  key_id: string;
  challenge: string;
  signature: string;
}

export type ApproverKeyLevel = 'L1' | 'L2' | 'L3';

/** #1697 `POST /v1/auth/approver-keys/attestation-challenge`: a one-time nonce (base64url) for Key Attestation. */
export interface AttestationChallenge {
  challenge: string;
  expires_at: string;
}

/** #1697: Android Key Attestation sent with a hardware-attested key. */
export interface ApproverKeyAttestation {
  format: 'android-key';
  challenge: string;
  /** The Keystore chain, leaf first, each certificate DER base64url. */
  chain: string[];
}

export interface ApproverKeyRegisterBody {
  public_key: string;
  label: string;
  key_kind: 'hardware-attested' | 'hardware-reported' | 'software';
  attestation?: ApproverKeyAttestation;
}

/** #702 `POST/GET /v1/auth/approver-keys`: a phone's approval key as the hub keeps it (public key only). */
export interface ApproverKey {
  key_id: string;
  label: string;
  key_kind: string;
  fingerprint: string;
  /** #1697: what enrolment proved (D-028). L2/L3 only for a verified hardware attestation; absent on older hubs (L1). */
  level?: ApproverKeyLevel;
  /** attested, attested_biometric_only, not_attested or software. */
  level_reason?: string;
  /** tee or strongbox, from the attestation; null when not attested. */
  security_level?: string | null;
  /** The attested make and model, when the phone shares it (this app never asks for device IDs, so usually null). */
  model?: string | null;
  created_at: string;
  last_used_at: string | null;
  revoked_at: string | null;
}

/** §12.6 `GET /v1/me`. */
export interface Me {
  principal: { id: string; kind: PrincipalKind; role: PrincipalRole; display_name?: string; username?: string };
  token: { id: string; scopes: string[]; expires_at: string | null; source?: string } | null;
  session: { id: string; expires_at: string; auth_method?: string; passkey_at?: string | null } | null;
  passkeys: number;
  /** An authenticator app is on for this account (session callers only). */
  totp?: boolean;
  scopes?: string[];
  capabilities: string[];
  step_up?: { passkeys_active: boolean; require_passkey_approval: boolean };
}

/**
 * §12.6 password sign-in for an existing account (#1726): the same `POST /v1/auth/login` the dashboard uses,
 * so the box applies the same limits (failures per minute, account lockout, the authenticator code when the
 * account has one). `client: 'app'` asks for a bearer and a refresh token instead of a cookie.
 */
export interface PasswordLoginBody {
  username: string;
  password: string;
  totp?: string;
  client: 'app';
  client_name?: string;
  install_id?: string;
}

/** §12.6 login answer for apps and the CLI (bearer, not cookie). */
export interface LoginResult {
  access_token: string;
  expires_at: string;
  refresh_token?: string;
  refresh_expires_at?: string;
  session?: { id: string; expires_at: string };
  /** Sent on sign-in (not on refresh). */
  principal?: { id: string; kind: PrincipalKind; role: PrincipalRole; display_name?: string };
}

/** §12.14 severities and inbox item. */
export type Severity = 'info' | 'warning' | 'critical';

export interface InboxItem {
  id: string;
  severity: Severity;
  topic: string;
  title: string;
  body: string;
  link: string | null;
  source: string;
  action_id?: string | null;
  alert_id?: string | null;
  created_at: string;
  read_at: string | null;
}

/** §12.14 alert record (`onemind.alert/v1`). */
export interface AlertRecord {
  id: string;
  type: string;
  severity: Severity;
  title: string;
  body: string;
  subject?: Record<string, string>;
  source_id?: string;
  state: 'open' | 'acknowledged' | 'resolved';
  dedupe_key?: string;
  opened_at: string;
  updated_at?: string;
  resolved_at?: string | null;
  occurrences?: number;
  flapping?: boolean;
  fix: { type: string; params: Record<string, unknown> } | null;
  learn_more_url?: string | null;
  topic?: string;
  link?: string | null;
  acked_by?: string | null;
  acked_at?: string | null;
}

/**
 * §12.14 push registration. `environment` and `bundle_id` are mobile proposals for the APNs relay (mobile/docs/push.md):
 * today's hub accepts only webpush and unifiedpush and refuses unknown fields, so the client sends them only for apns.
 */
export interface PushRegistrationRequest {
  platform: 'webpush' | 'unifiedpush' | 'apns';
  endpoint?: string;
  token?: string;
  keys?: { p256dh: string; auth: string };
  label: string;
  /** This app install (#715, lib/install.ts); only hubs with My devices accept it. */
  install_id?: string;
  environment?: 'sandbox' | 'production';
  bundle_id?: string;
}

/** What the hub answers (device_json): the endpoint and keys are sealed on the box and never returned. */
export interface PushRegistration {
  id: string;
  platform: PushRegistrationRequest['platform'];
  label: string;
  state?: string;
  created_at?: string;
  last_seen_at?: string | null;
}

/** #715 My devices (`GET /v1/me/devices`): a person's own phones, browsers and apps, each the credentials
 * that carry its name. Mirrors the gateway's OpenAPI schemas MyDevices / MyDevice / MyDeviceRemoved. */
export type MyDeviceSource = 'sessions' | 'passkeys' | 'approver_keys' | 'push';
export interface MyDeviceCredential {
  source: MyDeviceSource;
  id: string;
  label: string;
  detail: string;
  created_at: string | null;
  last_seen_at: string | null;
}
export interface MyDevice {
  id: string;
  label: string;
  kind: 'phone' | 'browser' | 'app' | 'unknown';
  current: boolean;
  last_seen_at: string | null;
  first_seen_at: string | null;
  credentials: MyDeviceCredential[];
}
export interface MyDevices {
  devices: MyDevice[];
  sources: Record<MyDeviceSource | 'mesh' | 'nats', boolean>;
}
/** `DELETE /v1/me/devices/{id}` (Lost this device): `removed` is false when there was nothing left to revoke. */
export interface MyDeviceRemoved {
  id: string;
  removed: boolean;
  revoked: Record<MyDeviceSource, number>;
}

/**
 * Device registry (docs/umbrel2/clients.md §4.4, CLIENT-2; not yet in the contract).
 * A device request files the owner-approved action `device.add`.
 */
export interface DeviceRequestBody {
  name: string;
  kind: 'phone';
  platform: 'ios' | 'android';
  app_version: string;
  os_version: string;
  jwk: EcPublicJwk;
}

export interface EcPublicJwk {
  kty: 'EC';
  crv: 'P-256';
  x: string;
  y: string;
}

export type DeviceState = 'pending' | 'active' | 'denied' | 'revoked';

export interface DeviceRequest {
  id: string;
  state: DeviceState;
  device_id?: string;
  action_id?: string | null;
  /** One-time code the requester polls with (clients.md §4.4). */
  poll_code?: string;
  /** Present once, when the request turns `active`. */
  one_time?: { refresh_token?: string };
}

/** §12.8 event envelope `onemind.event/v1`. */
export interface HubEvent {
  schema: 'onemind.event/v1';
  id: string;
  type: string;
  ts: string;
  subject?: Record<string, string>;
  severity?: Severity;
  data?: Record<string, unknown>;
}

/** §3 error codes plus the §12.2 additions. */
export type ApiErrorCode =
  | 'permission_denied'
  | 'stale_precondition'
  | 'expired'
  | 'conflict'
  | 'outcome_unknown'
  | 'not_found'
  | 'unauthenticated'
  | 'rate_limited'
  | 'unavailable'
  | 'payload_too_large'
  | 'policy_refused'
  /** The hub no longer serves this app's protocol generation (sdk/contracts/protocol-versions.md). */
  | 'upgrade_required';

/** §3 envelope with the optional §12.2 fields. Clients branch on `error` (and `reason`) only. */
export interface ApiErrorBody {
  error: string;
  message: string;
  reason?: string;
  request_id?: string;
  details?: ApiErrorDetail[];
  retry_after_s?: number | null;
}

/** One entry of an error's `details`. `attestation` (#1697): why the box refused a key attestation. */
export interface ApiErrorDetail {
  field?: string;
  problem?: string;
  attestation?: string;
  /** D-045/D-046: what this approval accepts; `password_available` means the account password alone will do. */
  approval_verification?: { required_level?: string; password_available?: boolean; password_totp_available?: boolean; box_available?: boolean };
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: ApiErrorCode | 'network' | 'unknown';
  /** §12.2 open-ended reason (`step_up_required`, `plan_changed`, …). */
  readonly reason?: string;
  readonly retryAfterS?: number;
  /** RFC 9449 §8: the server wants a fresh DPoP proof carrying this nonce. */
  readonly dpopNonce?: string;
  /** The error body's `details`, when the hub sent any (e.g. `[{ attestation: 'boot_unverified' }]`). */
  readonly details?: ApiErrorDetail[];

  constructor(
    status: number,
    code: ApiError['code'],
    message: string,
    extra: { reason?: string; retryAfterS?: number; dpopNonce?: string; details?: ApiErrorDetail[] } = {},
  ) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.reason = extra.reason;
    this.retryAfterS = extra.retryAfterS;
    this.dpopNonce = extra.dpopNonce;
    this.details = extra.details;
  }
}

/** §12.41 `GET`/`PUT /v1/onboarding/settings` (owner only). */
export interface FirstRunSettingsBody {
  box_name: string;
  time_zone: string;
  backup_choice: 'usb' | 'peer' | 's3' | 'later';
  backup_destination_id: string | null;
}
export interface FirstRunSettings extends Omit<FirstRunSettingsBody, 'box_name' | 'time_zone'> {
  box_name: string | null;
  time_zone: string | null;
  saved: boolean;
}

/** What `PUT /v1/onboarding/settings` did to the box clock: saving never changes it by itself; the hub files the
 *  owner-approved `system.set_timezone` action (state awaiting_approval), or says the box already uses the zone
 *  (in_use) or why nothing was filed (not_filed). */
export interface TimeZoneRequest {
  state: 'in_use' | 'not_filed' | (string & {});
  action_id: string | null;
  message: string | null;
}

export interface FirstRunSettingsSaved extends FirstRunSettings {
  time_zone_request?: TimeZoneRequest;
}

/** §12.40 `GET /v1/apps/{id}/plan?type=` and `POST /v1/plans`: what an action would do. Files nothing. */
export interface PlanPreview {
  type?: string;
  app_id: string;
  risk?: Risk;
  policy_verdict: 'needs_approval' | 'refused' | (string & {});
  reason?: string | null;
  plan: Plan & { from_version?: string; to_version?: string };
  plan_sha256: string;
}

/** §12.12 badge. */
export interface BackupBadge {
  state: 'verified' | 'unverified' | 'stale' | 'failing' | 'none' | (string & {});
  verified_at?: string | null;
  last_success_at?: string | null;
  reason?: string;
}
/** §12.12 `GET /v1/backups/status`. */
export interface BackupStatus {
  health: 'ok' | 'stale' | 'failing' | 'not_configured' | (string & {});
  last_success_at?: string | null;
  last_verified_restore_at?: string | null;
  next_run_at?: string | null;
  copies?: number;
  badges?: { box?: BackupBadge; system?: BackupBadge; apps?: Record<string, BackupBadge> };
}
/** §12.12 `GET /v1/backups/destinations` (never credentials). */
export interface BackupDestination {
  id: string;
  kind: 'usb' | 'box' | 's3' | 'rest' | (string & {});
  label: string;
  primary?: boolean;
  append_only?: boolean;
  state?: string;
  last_seen_at?: string | null;
  free_bytes?: number | null;
}
/** §12.12 `GET /v1/backups/runs`. */
export interface BackupRun {
  id: string;
  action_id?: string | null;
  reason?: string | null;
  destination_id?: string | null;
  state: string;
  started_at?: string | null;
  finished_at?: string | null;
  bytes_done?: number | null;
  bytes_total?: number | null;
}

/** §12.17 automation. */
export interface AutomationState {
  paused: boolean;
  changed_by?: unknown;
  changed_at?: string | null;
  reason?: string | null;
}
export interface AutomationRule {
  id: string;
  name: string;
  system?: boolean;
  revision?: number;
  enabled: boolean;
  trigger?: Record<string, unknown>;
  last_fired_at?: string | null;
  breaker?: 'closed' | 'open' | (string & {});
}
export interface AutomationRun {
  id: string;
  rule_id?: string;
  fired_at?: string;
  action_ids?: string[];
  outcome?: string;
}

/** `GET /v1/files/roots` and `/v1/files/list` (read only on the phone). */
export interface FileRoot {
  root: string;
  kind: string;
  name: string;
  path: string;
  access?: string;
  writable?: boolean;
  used_bytes?: number | null;
  quota_bytes?: number | null;
  free_bytes?: number | null;
}
/** `GET /v1/files/versions`: earlier copies of one file, newest first. `enabled` false means the box keeps no snapshot history. */
export interface FileVersion {
  version: string;
  cadence: string;
  taken_at: string;
  size: number;
  mtime: string;
}
export interface FileVersions {
  root: string;
  path: string;
  enabled: boolean;
  exists: boolean;
  versions: FileVersion[];
}
export interface FileEntry {
  name: string;
  type: 'file' | 'dir' | (string & {});
  size?: number | null;
  mtime?: string | null;
}

/** `GET /v1/migrate/plans`: read only on the phone (a copy or cutover needs a kubeconfig, which stays off phones). */
export interface MigratePlan {
  id: string;
  app_id?: string | null;
  name?: string | null;
  namespace?: string;
  state: string;
  last_error?: string | null;
  updated_at?: string | null;
}

/** #723: the approval card the gateway puts on every action (hold-to-approve, physical limits, preview). */
export type ApprovalCard = components['schemas']['ApprovalCard'];

/** UMB-P07 `/v1/me/home`: the person's Home document, generated from the gateway's OpenAPI (`@onemind/sdk`). */
export type { AppearanceView, HomeBody, HomeView } from '@onemind/sdk';

/** `GET /v1/users` (owner only, §12.6). */
export interface UserInfo {
  id: string;
  username: string | null;
  display_name: string;
  role: string;
  disabled?: boolean;
  created_at?: string | null;
  last_seen_at?: string | null;
  passkeys?: number;
}

/** `POST /v1/users`: the new person plus their sign-in code, returned exactly once (identity/service.py `one_time`). */
export interface CreatedUser extends UserInfo {
  one_time?: { enrolment_code: string; enrolment_url: string; expires_at?: string };
}

/** FAM-01 `GET /v1/family/profiles/{id}` (owner only): the limits on one child or teen. */
export interface FamilyProfile {
  allowed_apps?: string[] | null;
  max_age_rating?: number | null;
  blocked_tags?: string[];
  timezone?: string;
  windows?: unknown[] | null;
}

/** `GET /v1/tokens` row (owner sees all). An agent's scopes are what its token may do. */
export interface TokenInfo {
  id: string;
  name: string;
  principal_id: string;
  kind: string;
  scopes: string[];
  expires_at?: string | null;
  last_used_at?: string | null;
}

/** CORE-SEC-6 `GET`/`PUT /v1/agents/kill-switch`: while `on`, every AI agent is refused. */
export interface KillSwitch {
  on: boolean;
  changed_by?: { id: string; kind: PrincipalKind } | null;
  changed_at?: string | null;
  reason?: string | null;
}

/** `GET`/`PUT /v1/instance/mode`: the box's mode. Omni lasts 30 minutes and then falls back to `previous_mode`. */
export type HubMode = 'calm' | 'focus' | 'away' | 'night' | 'ops' | 'omni';
export interface HubModeState {
  mode: HubMode;
  previous_mode?: HubMode | null;
  expires_at?: string | null;
  observed_at: string;
}

/** C9 software Stop, `/v1/stop`. Tightening is open to every sign-in; releasing is owner-only and asks for a passkey. */
export type StopLevel = 'pause' | 'freeze' | 'safe_state';
export type StopDuration = '15m' | '1h' | 'until_resumed';
export interface StopRequest {
  scope: { kind: 'everything' | 'category' | 'place' | 'node' | 'started_by'; id?: string | null };
  level: StopLevel;
  duration: StopDuration;
}
export interface StopView extends StopRequest {
  id: string;
  active: boolean;
  created_at: string;
  expires_at: string | null;
  resumed_at: string | null;
  targets: { kind: string; id: string; status: 'confirmed' | 'unconfirmed'; detail: string }[];
}

// ---- System screens (OS updates, usage, network, controls) ----

/** One A/B slot as `GET /v1/os/updates` reports it (core/osupdate.py `node_view`); every field may be null. */
export interface OsSlot {
  name: string | null;
  bootname: string | null;
  state: string | null;
  boot_status: string | null;
  bundle_version: string | null;
}
export interface OsNodeUpdate {
  node_id: string;
  hostname: string | null;
  status: string | null;
  last_seen: string | null;
  /** false: this machine runs no update service. */
  reported: boolean;
  channel: string | null;
  current_version: string | null;
  available_version: string | null;
  state: string | null;
  last_check: string | null;
  last_result: string | null;
  rauc: { present: boolean; booted_slot: string | null; slots: OsSlot[] };
}
export interface OsUpdateStatus {
  nodes: OsNodeUpdate[];
  /** `available: false` while the hub cannot reach the box's update engine; an approved install then does not run. */
  install: { available: boolean; reason?: string; message?: string };
}
export interface OsUpdateHistory {
  events: Array<{ node_id: string; state: string; version: string | null; last_result: string | null; observed_at: string }>;
  requests: Array<{ action_id: string; state: string; node_id: string | null; version: string | null; message: string | null }>;
}

/** `GET /v1/monitoring/summary`. */
export interface MonitoringSummary {
  nodes: { online: number; stale: number; offline: number };
  apps: Record<string, number>;
  open_alerts: Record<string, number>;
  at: string;
}
/** `GET /v1/nodes/{id}/metrics`; `null` where the node reported no value. */
export interface NodeMetrics {
  node_id: string;
  source: string;
  samples: Array<{
    at: string;
    cpu_pct: number | null;
    mem_used_mb: number | null;
    mem_total_mb: number | null;
    disk_free_gb: number | null;
    disk_total_gb: number | null;
    temp_c: number | null;
    load1: number | null;
  }>;
}
/** `GET /v1/apps/{id}/metrics`; empty `components` when the hub has no metrics source. */
export interface AppMetrics {
  app_id: string;
  at: string;
  components: Array<{ name: string; cpu_millicores: number | null; mem_mb: number | null; restarts: number }>;
}
/** `GET /v1/ssh` (owner only): the box's SSH switch, its rules and the keys that may log in. */
export interface SshView {
  service: { available: boolean; reason: string | null; message: string | null; state: string; enabled: boolean; running: boolean; port: number; user: string; reach: string[]; password_login: boolean };
  keys: Array<{ id: string; fingerprint: string; type: string; bits: number | null; comment: string }>;
}
/** `GET /v1/mesh` (the names and mode only; addresses are never asked for). */
export interface MeshView {
  mode: string;
  box: string;
  https?: boolean;
  names?: { lan?: string[]; mesh?: string[] };
}

/**
 * Restart / shut down / troubleshoot. UNVERIFIED: the hub serves no such route today (the plan preview
 * `POST /v1/plans` takes app types only), so the screen stays hidden until `OP.systemPlan` appears in
 * /openapi.json. The shape mirrors PlanPreview without an app.
 */
export type SystemControlType = 'system.restart' | 'system.shutdown' | 'system.troubleshoot';
export interface SystemPlanPreview {
  type?: string;
  policy_verdict: 'needs_approval' | 'refused' | (string & {});
  reason?: string | null;
  risk?: Risk;
  plan: Plan;
  plan_sha256: string;
}

/** `GET /v1/status`: one state per source; a source that cannot be read is `unknown`, never `ok`. */
export type { StatusView } from '@onemind/sdk';
export type SourceStatus = SdkStatusView['alerts'];
export type HealthState = SdkStatusView['state'];

/** `GET /v1/sites`: a site's reference anchors (plan x,y in metres with their WGS-84 place), floors and areas. */
export type GeoSite = components['schemas']['GeoSite'];
/** `GET /v1/map/packs`: the PMTiles packs installed on the box (id, region, bytes, sha256) and its free bytes. */
export type MapPacks = components['schemas']['Packs'];
export type MapPack = components['schemas']['InstalledPack'];

/** Move to OneMind (`/v1/move/*`): one move per person, three real numbers per kind, the clean-up lock. */
export type MoveJob = components['schemas']['MoveJob'];
export type MoveKindProgress = components['schemas']['MoveKindProgress'];
export type MoveKindOption = components['schemas']['MoveKindOption'];
export type MoveContactIn = components['schemas']['ContactIn'];
export type MoveEventIn = components['schemas']['EventIn'];
export type MoveKind = MoveKindOption['kind'];

/** G8: the sensors a phone may lend to its box, one approval at a time. */
export type PhoneSensor = 'camera' | 'microphone' | 'gps' | 'notifications';
export type PhoneNetwork = 'wifi' | 'cellular' | 'ethernet' | 'offline' | 'other';
/** `PUT /v1/me/phone-node`: only what the person chose to share. */
export interface PhoneNodeReport {
  label: string;
  battery_pct?: number | null;
  charging?: boolean | null;
  storage_free_bytes?: number | null;
  storage_total_bytes?: number | null;
  network: PhoneNetwork;
  share_position: boolean;
  latitude?: number | null;
  longitude?: number | null;
  accuracy_m?: number | null;
  lends: PhoneSensor[];
}
/** `GET /v1/phone-nodes`: this person's phones as the box sees them. */
export interface PhoneNodeView {
  id: string;
  kind: 'phone';
  label: string;
  status: NodeStatus;
  last_seen: string;
  battery_pct: number | null;
  charging: boolean | null;
  storage_free_bytes: number | null;
  storage_total_bytes: number | null;
  network: PhoneNetwork;
  position: { latitude: number; longitude: number; accuracy_m: number | null } | null;
  lends: PhoneSensor[];
  grants: Array<{ sensor: PhoneSensor; until: string }>;
}
export interface PhoneSensorRequest {
  id: string;
  phone_id: string;
  sensor: PhoneSensor;
  reason: string;
  requested_by: string;
  created_at: string;
  expires_at: string;
  state: 'pending' | 'allowed' | 'denied' | 'expired';
}

// ---- Files and Photos beyond browsing (surface parity, phone scope) ----
/** `GET /v1/files/stat`. */
export interface FileStat { root: string; path: string; name: string; type: string; size: number | null; mtime: string }
/** `GET /v1/files/preview`: what the box can show of a file without sending all of it. */
export interface FilePreview { mime: string; kind: string; size: number; inline_safe: boolean; image?: { width: number; height: number } | null; text?: { excerpt: string; truncated: boolean } }
/** `POST /v1/files/ops` bodies the phone sends. A rename or trash may come back as a request waiting for approval. */
export type FileOpBody =
  | { op: 'mkdir'; root: string; path: string }
  | { op: 'rename'; root: string; path: string; name: string }
  | { op: 'trash'; root: string; path: string }
  | { op: 'restore_trash'; trash_id: string };
export type FileOpResult = Record<string, unknown> & { id?: string; state?: string };
export interface TrashItem { id: string; trash: 'home' | 'shared'; root: string; path: string; name: string; type: string; size: number; trashed_at: string; purge_at: string }
export interface FileGrant { id: string; subject: { kind: string; id: string }; slot: string | null; root: string; path: string; access: string; revoked_at: string | null }
export interface FileRequest {
  id: string; type: string; risk: string; state: string; reason: string | null; plan_sha256: string; expires_at: string;
  plan: { summary?: string; password?: boolean; items?: { root?: string; path?: string; kind?: string }[] };
  requested_by: { id: string; kind: string }; deny_reason: string | null;
}
export interface ShareLink { id: string; name: string; created_by: string; state: string; items: { kind: string; root?: string; path?: string; hidden?: boolean }[]; password: boolean; created_at: string; expires_at: string; opened_count: number }
export interface CreatedShare { id: string; state: string; one_time: { token: string; path: string; url: string } }
export interface HeldDownload { id: string; name: string; person_id?: string | null; reason: string; received_at: string; sha256: string; size: number; state: string; verdict: string }
export interface AppPassword { id: string; person_id: string; label: string; scopes: string[]; created_at: string; last_used_at: string | null }
export interface AppPasswords { app_passwords: AppPassword[]; pim_dav?: { enabled?: boolean } }
export interface MadeAppPassword { username: string; password: string }
/** `GET /v1/photos/library`: what the box holds of this person's photos, and how safe each is. */
export type PhotoLevel = 'on_box' | 'in_backup' | 'in_verified_backup';
export interface PhotoItem { id: string; file_name: string; level: PhotoLevel; size: number; taken_at: string }
export interface PhotoPage { items: PhotoItem[]; next_cursor?: string | null }
export interface PhotoPin { id: string; file_name: string; lat: number; lon: number; taken_at: string }
export interface PhotoReceipt { client_key: string; hash: string; level: PhotoLevel; received_at: string }
export interface PhotoReceiptPage { items: PhotoReceipt[]; next_cursor?: string | null }
export interface PhotosSwitch { enabled: boolean; can_change: boolean; operator_off: boolean; owner_switch_on: boolean; pending_action_id?: string | null }
