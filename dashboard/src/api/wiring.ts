// SPDX-License-Identifier: Apache-2.0
// The routes added after contract v0 (sdk/openapi/onemind-v1.json, contract §12): sign-in and
// sessions, people, API tokens, notifications, monitoring and the audit chain. Shapes mirror what
// the gateway returns (core/onemind_core/routers/*); the OpenAPI file only names the request bodies.
// Every method is one route. The dashboard calls nothing else.
import type { components } from '@onemind/sdk';
import type { Action } from './types';

/** GET /v1/family/profiles/{id}: a person's private family controls (FAM-01), straight from the SDK types. */
export type FamilyProfile = components['schemas']['FamilyProfile'];

/** Default age rating a new child or teen starts with (FAM-01, founder decision 2026-11-21). Mirrors core ROLE_PRESETS. */
export const AGE_PRESETS: Partial<Record<string, number>> = { child: 12, teen: 16 };

export type PersonRole = 'owner' | 'adult' | 'teen' | 'child' | 'guest';

export interface PrincipalInfo {
  id: string;
  kind: string;
  role?: string | null;
  display_name?: string;
  username?: string;
}

/** POST /v1/auth/login and /v1/auth/setup (client "browser": the sign-in is a cookie, so no token comes back; only the
 *  demo's hub, which has no cookies, answers with one). */
export interface LoginResult {
  access_token?: string;
  expires_at: string;
  principal: PrincipalInfo;
  session: { id: string; expires_at: string };
}

export interface Me extends Partial<Pick<components['schemas']['Me'], 'totp' | 'totp_recovery_codes_left' | 'email' | 'email_verified' | 'setup_pending'>> {
  principal: PrincipalInfo;
  token: { id: string; scopes: string[]; expires_at: string | null; source: string } | null;
  session: { id: string; expires_at: string; auth_method: string; passkey_at: string | null } | null;
  passkeys: number;
  scopes: string[];
  capabilities: string[];
  step_up: { passkeys_active: boolean; require_passkey_approval: boolean };
}

export interface SessionInfo {
  id: string;
  principal_id: string;
  client: string;
  transport: string;
  auth_method: string;
  created_at: string;
  last_seen_at: string;
  expires_at: string;
  current: boolean;
}

export interface PasskeyInfo {
  credential_id: string;
  label: string | null;
  created_at: string;
  last_used_at: string | null;
}

/** WebAuthn options as the gateway sends them (base64url strings, JSON). */
export interface WebAuthnOptions {
  challenge_id: string;
  expires_at: string;
  publicKey: Record<string, unknown>;
}

export type PasskeyRegisterOptions = components['schemas']['PasskeyRegisterOptions'];

export interface UserInfo {
  id: string;
  username: string | null;
  display_name: string;
  role: PersonRole;
  created_at: string;
  last_seen_at: string | null;
  disabled: boolean;
  enrolled: boolean;
  passkeys: number;
  totp: boolean;
}
export type AgentInfo = components['schemas']['AgentView'];
export type UserCreated = components['schemas']['UserInvite'];

export interface TokenInfo {
  id: string;
  prefix: string | null;
  name: string;
  principal_id: string;
  kind: string;
  scopes: string[];
  created_at: string | null;
  expires_at: string | null;
  last_used_at: string | null;
  revoked_at: string | null;
  source: string;
  owner_user_id: string | null;
}
export interface TokenCreated extends TokenInfo {
  /** Shown once. The dashboard keeps it in component state only, never in storage. */
  one_time: { token: string };
}

export type Severity = 'info' | 'warning' | 'critical';

/** A button on a notification. `revoke` (set only by the gateway on an approval.auto notice) ends the rule `policy_id` names. */
export interface NotificationAction {
  id: string;
  label: string;
  kind: 'open' | 'request' | 'revoke';
  link?: string | null;
  request?: Record<string, unknown> | null;
  policy_id?: string | null;
}

export interface NotificationItem {
  id: string;
  severity: Severity;
  topic: string;
  title: string;
  body: string;
  link: string | null;
  source: string | null;
  action_id: string | null;
  alert_id: string | null;
  created_at: string;
  read_at: string | null;
  /** Buttons the gateway attached (an approval.auto notice carries Revoke rule, never Approve). */
  actions?: NotificationAction[];
}

export interface ChannelInfo {
  id: string;
  kind: string;
  label: string;
  content_level: 'opaque' | 'title' | 'full' | null;
  config: Record<string, unknown>;
  verified: boolean;
  state: string;
  last_error: string | null;
  owner_person_id: string | null;
  secret: 'provided' | null;
  created_at: string;
  updated_at: string;
}
export interface ChannelTestResult {
  delivered: boolean;
  latency_ms: number;
  error?: string | null;
  receipt?: { status: number; provider_id: string | null };
}
export interface ChannelInput {
  kind: string;
  label: string;
  config: Record<string, unknown>;
  content_level?: 'opaque' | 'title' | 'full' | null;
  secret?: string | null;
}

export interface AlertFix {
  type: string;
  params: Record<string, unknown>;
  label?: string;
}
export interface AlertInfo {
  schema: 'onemind.alert/v1';
  id: string;
  type: string;
  severity: Severity;
  title: string;
  body: string;
  subject: Record<string, unknown>;
  state: 'open' | 'acknowledged' | 'resolved';
  occurrences: number;
  flapping: boolean;
  opened_at: string;
  updated_at: string;
  resolved_at: string | null;
  fix: AlertFix | null;
  learn_more_url: string | null;
  topic: string | null;
  link: string | null;
  acked_by: string | null;
  acked_at: string | null;
}

export interface MonitoringSummary {
  nodes: { online: number; stale: number; offline: number };
  apps: Record<string, number>;
  open_alerts: Record<Severity, number>;
  storage: Array<{ node_id: string; state: string | null }>;
  at: string;
}

export interface AuditRecord {
  seq: number;
  ts: string;
  event: string;
  principal: { id: string; kind: string; role?: string | null } | null;
  action_id: string | null;
  data: Record<string, unknown>;
  hash: string;
  prev_hash: string;
}
export interface AuditVerifyResult {
  ok: boolean;
  records: number;
  first_bad_seq: number | null;
  head: { seq: number; hash: string } | null;
  checked_at: string;
  reason: string;
}

export interface WiringApi {
  // sign-in (no credentials needed)
  loginOptions(): Promise<WebAuthnOptions>;
  loginPassword(body: { username: string; password: string; totp?: string }): Promise<LoginResult>;
  loginPasskey(credential: Record<string, unknown>): Promise<LoginResult>;
  /** First owner: `setupToken` is the install owner token or first-boot token, sent as the bearer. */
  setup(setupToken: string, body: { username: string; display_name: string; password: string }): Promise<LoginResult>;
  setupStatus?(): Promise<components['schemas']['SetupStatus']>;
  setupOptions?(): Promise<components['schemas']['BoxChallenge']>;
  setupAtBox?(body: Omit<components['schemas']['SetupBody'], 'client'>): Promise<LoginResult>;
  /** The box's own screen only (kiosk): the box code while setup is open, the phone pairing QR while an owner opened it. 404 elsewhere. */
  kioskScreen?(): Promise<components['schemas']['KioskScreen']>;
  setupKit?(): Promise<components['schemas']['SetupKit']>;
  finishSetup?(body: components['schemas']['SetupFinishBody']): Promise<void>;
  recoveryOptions?(body: components['schemas']['RecoveryOptionsBody']): Promise<components['schemas']['BoxChallenge']>;
  resetPasswordAtBox?(body: components['schemas']['RecoveryResetBody']): Promise<components['schemas']['RecoveryReset']>;
  enrol(body: { code: string; username?: string; password: string }): Promise<LoginResult>;
  /** Sign an owner in with the one-time code from the box's rescue screen, at home only. */
  redeemBoxCode?(code: string): Promise<LoginResult>;
  // the signed-in person
  me(): Promise<Me>;
  updateIdentityEmail?(email: string | null): Promise<void>;
  emailOptions?(): Promise<components['schemas']['BoxChallenge']>;
  verifyIdentityEmail?(body: components['schemas']['EmailCodeBody']): Promise<void>;
  setupTotp?(body?: { password?: string }): Promise<components['schemas']['TotpSetup']>;
  confirmTotp?(body: components['schemas']['TotpConfirmBody']): Promise<components['schemas']['TotpRecoveryCodes'] | void>;
  newTotpRecoveryCodes?(body: components['schemas']['PasswordOnlyBody']): Promise<components['schemas']['TotpRecoveryCodes']>;
  disableTotp?(body: components['schemas']['PasswordOnlyBody']): Promise<void>;
  changePassword?(body: components['schemas']['PasswordBody']): Promise<void>;
  /** `csrf`: the value of the session meant, when it may have been replaced meanwhile (lib/tellHub.ts). */
  logout(csrf?: string): Promise<void>;
  /** Lock this browser's own sign-in at the hub (POST /v1/auth/session/lock). Absent on the mock gateway. */
  lockSession?(csrf?: string): Promise<void>;
  sessions(): Promise<SessionInfo[]>;
  revokeSession(id: string): Promise<void>;
  passkeys(): Promise<PasskeyInfo[]>;
  passkeyRegisterOptions(): Promise<PasskeyRegisterOptions>;
  passkeyRegister(credential: Record<string, unknown>, label?: string, boxCode?: string): Promise<PasskeyInfo>;
  deletePasskey(id: string): Promise<void>;
  // people and tokens
  users(): Promise<UserInfo[]>;
  /** GET /v1/agents: the agents the hub knows (owner only). */
  agents(): Promise<AgentInfo[]>;
  createUser(body: components['schemas']['UserCreateBody'] & { role: PersonRole }): Promise<UserCreated>;
  reissueInvite?(userId: string): Promise<components['schemas']['Action']>;
  claimInvite?(actionId: string): Promise<UserCreated>;
  updateUser(id: string, body: { display_name?: string; role?: PersonRole }): Promise<UserInfo>;
  disableUser(id: string): Promise<UserInfo>;
  familyProfile(id: string): Promise<FamilyProfile>;
  tokens(): Promise<TokenInfo[]>;
  createToken(body: { name: string; principal?: 'self' | { kind: 'agent'; id: string }; expires_in_days?: number }): Promise<TokenCreated>;
  rotateToken(id: string, graceS?: number): Promise<TokenCreated>;
  revokeToken(id: string): Promise<void>;
  // notifications
  notifications(opts?: { unread?: boolean; limit?: number; signal?: AbortSignal }): Promise<NotificationItem[]>;
  markRead(id: string): Promise<NotificationItem>;
  markAllRead(): Promise<{ marked: number }>;
  channels(): Promise<ChannelInfo[]>;
  createChannel(body: ChannelInput): Promise<ChannelInfo>;
  deleteChannel(id: string): Promise<void>;
  testChannel(id: string): Promise<ChannelTestResult>;
  // monitoring
  monitoring(): Promise<MonitoringSummary>;
  alerts(state?: string, signal?: AbortSignal): Promise<AlertInfo[]>;
  ackAlert(id: string): Promise<AlertInfo>;
  resolveAlert(id: string): Promise<AlertInfo>;
  /** Always `approve: false`: the fix becomes a request in Approvals. This client never approves in the same call. */
  askToFix(id: string, reason?: string): Promise<Action>;
  // audit
  /** Oldest first from `after_seq` (exclusive); callers wanting the newest page pass head.seq - limit. */
  auditEvents(opts?: { limit?: number; after_seq?: number }): Promise<AuditRecord[]>;
  auditVerify(): Promise<AuditVerifyResult>;
}
