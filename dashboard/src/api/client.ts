// SPDX-License-Identifier: Apache-2.0
import type { WiringApi } from './wiring';
import { approveWithStepUp } from '../lib/approve';
import { getPasskey } from '../lib/webauthn';
import { askBoxCode } from '../lib/boxcode';
import { askVerification } from '../lib/verification';
import { withProtocol } from '../lib/protocol';
import { bearer, CSRF_HEADER, csrfToken, withBrowserSession } from '../lib/browserSession';
import { withRateLimitRetry } from '../lib/rateLimit';
import { withReadCoalescing } from '../lib/coalesce';
import { uuidv4 } from '../lib/uuid';
import type * as W from './wiring';
import { completeStepUp, OneMind, OneMindError, parseJoinQR, STEP_UP_HEADER, stepUpOf, type components, type operations, type StepUpRequest } from '@onemind/sdk';
import type { FabricSummary, JoinTicket, MeshView, PhonePairing } from '@onemind/ui';
import type { AppSecrets, SealedInput, SecretsPublicKey } from '@onemind/ui';

/** `POST /v1/browsers/{app_id}/session` (#692): the person's own browser host and profile. */
export type BrowserSession = components['schemas']['BrowserSession'];

/** `GET /v1/os/about` (UMB-P14): device facts per node; never a serial number or an address. */
export type AboutBox = components['schemas']['About'];

/** `GET /v1/system/ups` (IMG-06): the UPS on the box, read only; present=false when it has none. */
export type UpsStatus = components['schemas']['UpsStatus'];

/** `GET /v1/system/position` (I2): where the box is, from a GNSS receiver plugged into it; read only. */
export type BoxPosition = components['schemas']['BoxPosition'];
import {
  ApiError,
  type Action,
  type ActionRequest,
  type ActionType, type AppParams, type ApproveBody, type PlanPreview, type AppSettings, type AppReleases,
  type AppDependencies, type AppHostPorts, type CommunitySource, type CustomApp, type CustomPlan, type CustomRollbackPlan, type DeployPlan, type Kit,
  type ApiErrorBody,
  type CatalogApp,
  type Instance,
  type MachineCapabilities,
  type MachineRecord,
  type MachineSnapshot,
  type NodeRecord,
} from './types';

/**
 * Everything the dashboard is allowed to ask the hub. One method per §3 route,
 * nothing else (contract §5: "it calls only the §3 API").
 */
export type PluginKeyInfo = components["schemas"]["SigningKey"];
export type PluginKeyInput = components["schemas"]["KeyRequest"];
export type PluginKeyRevokeInput = components["schemas"]["RevokeRequest"];

/** GET /v1/notifications/summary (#682): the caller's unread state, kept on the hub. */
export type NotificationSummary = components["schemas"]["NotificationSummary"];

/** `GET /v1/plugins`: installed plugins and the five defined places each one uses. */
export type PluginInfo = components["schemas"]["PluginSummary"];

export type AgentView = components['schemas']['AgentView'];
export type AgentCancelled = components['schemas']['AgentCancelled'];
export type AgentNatsKey = components['schemas']['AgentNatsKey'];
export type PluginSettingsView = components['schemas']['SettingsView'];
export type PluginSettingsBody = components['schemas']['SettingsRequest'];
export type BridgeStatus = components['schemas']['BridgeStatus'];
export type AppCredentials = components['schemas']['AppCredentials'];
export type PushRegistration = components['schemas']['PushRegistration'];
export type JoinTicketRow = { ticket_id: string; role: string; expires_at: string; used_at: string | null; revoked: boolean };

export interface OneMindApi extends WiringApi {
  /** Installed plugins. Absent on the mock gateway and test doubles. */
  plugins?(): Promise<PluginInfo[]>;
  /** One call for the bell's unread state. Absent on the mock gateway and test doubles. */
  notificationSummary?(signal?: AbortSignal): Promise<NotificationSummary>;
  pluginSigningKeys?(): Promise<components["schemas"]["SigningKeys"]>;
  requestPluginSigningKey?(body: PluginKeyInput): Promise<components["schemas"]["Action"]>;
  revokePluginSigningKey?(keyId: string, body: PluginKeyRevokeInput): Promise<components["schemas"]["Action"]>;
  onboardingSettings(): Promise<FirstRunSettings>;
  saveOnboardingSettings(body: FirstRunSettingsBody): Promise<FirstRunSettings>;
  /** Server-side wizard state: whether to open the wizard and where the emergency kit stands. */
  onboardingState(): Promise<FirstRunState>;
  /** Requests, approves and claims the emergency kit (only the approving session can claim it). Callers must only keep the key in memory. */
  issueKit?(): Promise<IssuedKitResponse>;
  kitState?(): Promise<components['schemas']['KitState']>;
  confirmKit?(answers: KitConfirmBody['answers'], fingerprint?: KitConfirmBody['fingerprint']): Promise<void>;
  backupDestinations(): Promise<BackupDestinationRecord[]>;
  healthz(): Promise<{ ok: boolean }>;
  instance(): Promise<Instance>;
  /** GET /v1/instance/name: open, so the sign-in page can say which box this is. Absent on test doubles. */
  instanceName?(): Promise<{ name: string }>;
  /** GET /v1/instance/address: the box's own <name>.local and its web address; apps open below that name (WO-115). Absent on test doubles. */
  instanceAddress?(): Promise<components['schemas']['InstanceAddress']>;
  /** GET /v1/instance/dev-layer: open; whether lab dev code (scripts/lab-dev.sh) runs, for the DEV banner. Absent on test doubles. */
  devLayer?(): Promise<components['schemas']['DevLayer']>;
  /** PUT /v1/instance/name (P-05): asks to rename the box. Files an action an owner approves; absent on test doubles. */
  renameInstance?(name: string): Promise<Action>;
  nodes(): Promise<NodeRecord[]>;
  node(nodeId: string): Promise<NodeRecord>;
  apps(): Promise<CatalogApp[]>;
  /** UMB-P14: absent on the mock gateway, which has no device facts. */
  about?(): Promise<AboutBox>;
  /** IMG-06: absent on the mock gateway, which has no UPS. */
  ups?(): Promise<UpsStatus>;
  /** I2: absent on the mock gateway, which has no GNSS receiver. */
  position?(): Promise<BoxPosition>;
  /** MACH-01: absent on the mock gateway, which has no machines. */
  machines?(): Promise<MachineRecord[]>;
  machineCapabilities?(): Promise<MachineCapabilities>;
  /** CORE-FABRIC: mesh and fabric reads, the owner's one-time join ticket, the box CA. Absent on the mock gateway. */
  meshView?(): Promise<MeshView>;
  fabricSummary?(): Promise<FabricSummary>;
  tlsInfo?(): Promise<TlsInfo>;
  createJoinTicket?(role: 'worker' | 'leaf'): Promise<JoinTicket>;
  createPhoneJoinTicket?(): Promise<PhonePairing | undefined>;
  /** True once the box has seen this phone pairing code used (GET /v1/fabric/join-tickets, owner only). */
  phonePaired?(pairing: PhonePairing): Promise<boolean>;
  /** Where the open box CA certificate is served (GET /v1/tls/ca.crt); a plain link, no token needed. */
  caCertUrl?(format: 'der' | 'pem'): string;
  machineSnapshots?(name: string): Promise<MachineSnapshot[]>;
  appPlan?(id: string): Promise<PlanPreview>;
  previewAction?(type: ActionType, params: AppParams): Promise<PlanPreview>;
  /** I15 push-to-talk: one short clip in, the words out. Text only: nothing is run or approved. */
  voiceCommand?(clip: Blob, labels: string[]): Promise<string>;
  appSettings?(id: string): Promise<AppSettings>;
  appLogs?(id: string): Promise<string>;
  /** The app's kept releases and what rolling it back would return (GET /v1/apps/{id}/releases). */
  appReleases?(id: string): Promise<AppReleases>;
  /** Which secret keys an app declares and whether each is set. Never a value. */
  appSecrets?(id: string): Promise<AppSecrets>;
  /** The box key the browser seals secret values to. */
  secretsPublicKey?(): Promise<SecretsPublicKey>;
  /** Files an `app.configure` with sealed secret changes; it waits in Approvals for the owner. */
  requestSecretsChange?(id: string, body: SecretsChangeBody, key: { idempotency_key: string; expires_at: string }): Promise<Action>;
  appDependencies?(id: string): Promise<AppDependencies>;
  appHostPorts?(id: string): Promise<AppHostPorts>;
  /** Sets the sign-in cookie app hosts accept (POST /v1/auth/app-session). Absent on the mock gateway. */
  openAppSession?(): Promise<void>;
  /** Owner screens (agents, plugins, bridges, sources, custom apps, alerts, app logins, push devices, join codes). Absent on the mock gateway. */
  agent?(name: string): Promise<AgentView>;
  setAgentBudget?(name: string, budgetPerDay: number): Promise<AgentView>;
  cancelAgent?(name: string): Promise<AgentCancelled>;
  resumeAgent?(name: string): Promise<AgentView>;
  agentNatsKey?(name: string): Promise<AgentNatsKey>;
  setAgentNatsKey?(name: string, nkey: string): Promise<AgentNatsKey>;
  removeAgentNatsKey?(name: string): Promise<AgentNatsKey>;
  plugin?(id: string): Promise<PluginInfo>;
  pluginSettings?(id: string): Promise<PluginSettingsView>;
  requestPluginSettings?(id: string, body: PluginSettingsBody): Promise<Action>;
  pluginTools?(id: string): Promise<Array<Record<string, unknown>>>;
  bridge?(id: string): Promise<BridgeStatus>;
  resumeBridge?(id: string): Promise<BridgeStatus>;
  source?(id: string): Promise<CommunitySource>;
  customApp?(id: string): Promise<CustomApp>;
  appCredentials?(id: string): Promise<AppCredentials>;
  appOwnerOverride?(id: string): Promise<Record<string, unknown>>;
  alertById?(id: string): Promise<W.AlertInfo>;
  /** Signs this browser out of the app hosts (DELETE /v1/auth/app-session). */
  clearAppSession?(): Promise<void>;
  pushRegistrations?(): Promise<PushRegistration[]>;
  removePushRegistration?(deviceId: string): Promise<void>;
  joinTickets?(): Promise<JoinTicketRow[]>;
  revokeJoinTicket?(ticketId: string): Promise<void>;
  /** #692: start the signed-in person's own browser pod (their profile is made the first time). Absent on the mock gateway. */
  openBrowser?(appId: string): Promise<BrowserSession>;
  /** #692: stop the person's browser pod; the profile stays. */
  closeBrowser?(appId: string): Promise<BrowserSession>;
  /** #692: file browser.profile.reset for the person's own profile; nothing is erased until an owner approves. */
  resetBrowserProfile?(appId: string): Promise<Action>;
  sources?(): Promise<CommunitySource[]>;
  /** Files a `source.add` request; it waits in Approvals until the owner approves it. */
  requestSourceAdd?(params: SourceAddParams, key: { idempotency_key: string; expires_at: string }): Promise<Action>;
  /** Market 2.0 task 7 (owner only): pins images, checks and scans a Compose file; installs nothing. */
  planCompose?(body: { app_id: string; name?: string; compose: string }): Promise<DeployPlan>;
  /** Market 2.0 task 7 (owner only): renders a Helm chart in a locked-down job, checks and scans it; installs nothing. */
  planHelm?(body: { app_id: string; name?: string; chart: string; version: string; repo?: string }): Promise<DeployPlan>;
  /** One-step image install (owner only): pins an image name to its digest on the box, checks and scans it; installs nothing. */
  planImage?(body: { image: string; app_id?: string; name?: string; port?: number }): Promise<DeployPlan>;
  /** Market 3.0 task 13: the kits on this box with each member's status, tier and risk level. Read only. */
  kits?(): Promise<Kit[]>;
  /** One kit with the state of each member (GET /v1/kits/{kit_id}); 404 when the box has no such kit. */
  kit?(id: string): Promise<Kit>;
  /** Files one kit.install for these apps of the kit (default: every app not installed yet); the owner approves it once. */
  installKit?(id: string, apps?: string[]): Promise<Action>;
  /** PLG-GIT-01: apps linked from a Git repository, with their revisions. */
  customApps?(): Promise<CustomApp[]>;
  /** Fetches and checks a repository (owner only). Records a revision; installs nothing. */
  planCustomApp?(body: { url: string; ref: string }): Promise<CustomPlan>;
  /** Points the catalog at an earlier deployed revision (owner only); the update that applies it waits in Approvals. */
  rollbackCustomApp?(appId: string, revision?: number): Promise<CustomRollbackPlan>;
  createAction(req: ActionRequest): Promise<Action>;
  actions(): Promise<Action[]>;
  action(id: string): Promise<Action>;
  approve(id: string, body?: ApproveBody): Promise<Action>;
  /** §12.4: proof challenge bound to this action and its plan. Absent on the demo gateway. */
  approveOptions?(id: string, body?: Partial<components['schemas']['ApprovalOptionsBody']>): Promise<ApproveOptions>;
  deny(id: string): Promise<Action>;
  /** Hub clock minus browser clock (ms), learned from responses; undefined until known. */
  hubOffsetMs(): number | undefined;
  /**
   * GET /v1/events (SSE) through the SDK: calls `onEvent` for each event until `signal` aborts.
   * Rejects when the hub has no stream (4xx), so the caller keeps polling. Absent on the mock gateway.
   */
  watchEvents?(onEvent: (type: string) => void, signal: AbortSignal): Promise<void>;
  /** GET /v1/backups/status, validated to be an object. Absent on the mock gateway. */
  backupsStatus?(): Promise<Record<string, unknown>>;
  /** GET /v1/os/updates, validated to be an object. Absent on the mock gateway. */
  osUpdates?(): Promise<Record<string, unknown>>;
}

/** GET /v1/tls (core routers/net.py). */
export interface TlsInfo { ca_sha256: string; names: string[]; not_after: string | null; https: boolean }

/** POST /v1/actions/{id}/approve-options: sign `publicKey` with a passkey, then approve with the result. */
type ApprovalChallenge = components['schemas']['ApprovalChallenge'];
export type ApproveOptions = Pick<ApprovalChallenge, 'challenge' | 'action_sha256' | 'plan_sha256' | 'expires_at' | 'publicKey'>
  & Partial<Pick<ApprovalChallenge, 'required_level' | 'box_code_required' | 'box_available' | 'password_totp_available' | 'password_available'>>;
export type FirstRunSettingsBody = components['schemas']['OnboardingSettingsBody'];
export type FirstRunSettings = components['schemas']['OnboardingSettingsView'];
export interface SecretsChangeBody { sealed?: SealedInput; generate: string[]; clear: string[]; reason?: string }
export type FirstRunState = components['schemas']['OnboardingStateView'];
export type IssuedKitResponse = components['schemas']['IssuedKit'];
type KitConfirmBody = components['schemas']['KitConfirmBody'];
export interface SourceAddParams { name: string; url: string; commit: string }
export type BackupDestinationRecord = Pick<components['schemas']['BackupDestination'], 'id' | 'kind' | 'label'>;

const KNOWN_CODES = new Set([
  'permission_denied',
  'stale_precondition',
  'expired',
  'conflict',
  'outcome_unknown',
  'not_found',
  'unauthenticated',
  'rate_limited',
  'payload_too_large',
  'policy_refused',
  'unavailable',
  'upgrade_required',
]);

function isErrorBody(v: unknown): v is ApiErrorBody {
  return (
    typeof v === 'object' &&
    v !== null &&
    typeof (v as ApiErrorBody).error === 'string' &&
    KNOWN_CODES.has((v as ApiErrorBody).error)
  );
}

/** The step-up a refusal names (read by the SDK's own stepUpOf), or undefined. */
function stepUpIn(status: number, data: unknown): StepUpRequest | undefined {
  if (!isErrorBody(data)) return undefined;
  const details = (data as { details?: unknown }).details;
  return stepUpOf(new OneMindError(status, data.error, data.message, { reason: data.reason ?? undefined, details: Array.isArray(details) ? details : undefined }));
}

export type FetchLike = (input: string, init?: RequestInit) => Promise<Response>;

/** Anything but a read (GET, HEAD, OPTIONS) may change what a shared read returns. */
const isWrite = (method: string | undefined) => !['GET', 'HEAD', 'OPTIONS'].includes((method ?? 'GET').toUpperCase());

/** Real client: talks to the gateway over HTTP with a bearer token. */
export class HttpApi implements OneMindApi {
  private readonly sdk: OneMind;
  onboardingSettings = () => this.sdkCall<FirstRunSettings>('GET', '/v1/onboarding/settings');
  saveOnboardingSettings = (body: FirstRunSettingsBody) => this.sdkCall<FirstRunSettings>('PUT', '/v1/onboarding/settings', body);
  onboardingState = () => this.sdkCall<FirstRunState>('GET', '/v1/onboarding/state');
  kitState = () => this.sdkCall<components['schemas']['KitState']>('GET', '/v1/backups/kit');
  async issueKit(): Promise<IssuedKitResponse> {
    const action = await this.sdkCall<components['schemas']['Action']>('POST', '/v1/backups/kit/request');
    if (action.type !== 'backup.kit.issue' || !action.id) throw new ApiError(200, 'unknown', 'Invalid backup kit request');
    const approved = action.state === 'awaiting_approval'
      ? await approveWithStepUp(this, { id: action.id, plan_sha256: action.plan_sha256 ?? undefined }) : action;
    if (approved.state !== 'succeeded') {
      const message = approved.result?.message;
      throw new ApiError(409, 'stale_precondition', typeof message === 'string' ? message : 'The backup kit was not issued');
    }
    // Only this signed-in session (the one that approved) can claim the page, once: a lost reply is never retried.
    return this.sdkCall<IssuedKitResponse>('POST', `/v1/backups/kit/${encodeURIComponent(action.id)}/claim`, undefined, false, undefined, false);
  }
  async confirmKit(answers: KitConfirmBody['answers'], fingerprint?: KitConfirmBody['fingerprint']) {
    const body: KitConfirmBody = { answers, ...(fingerprint ? { fingerprint } : {}) };
    await this.sdkCall<components['schemas']['KitState']>('POST', '/v1/backups/kit/confirm', body, false, undefined, false);
  }
  backupDestinations = () => this.req<BackupDestinationRecord[]>('GET', '/v1/backups/destinations', undefined, 'array');
  private readonly base: string;
  private readonly token: string;
  private readonly fetchFn: FetchLike;
  private offsetMs: number | undefined;
  /** Identical reads asked together share one request; an answer is reused for a few seconds (this client holds one token). */
  private readonly shared = new Map<string, { at: number; value: Promise<unknown> }>();
  private sharedRead<T>(key: string, ttlMs: number, read: () => Promise<T>): Promise<T> {
    const hit = this.shared.get(key);
    if (hit && Date.now() - hit.at < ttlMs) return hit.value as Promise<T>;
    const value = read();
    const entry = { at: Date.now(), value };
    this.shared.set(key, entry);
    // A failed read is never reused: the next caller asks again.
    value.catch(() => { if (this.shared.get(key) === entry) this.shared.delete(key); });
    return value;
  }
  /** Any write may change what a shared read returns, so the next read goes to the hub. */
  private dropShared() { this.shared.clear(); }

  constructor(opts: { token: string; baseUrl?: string; fetchFn?: FetchLike }) {
    this.base = (opts.baseUrl ?? '').replace(/\/$/, '');
    this.token = opts.token;
    // Declares this build's protocol generation and watches the hub's range (lib/protocol.ts).
    // A read refused only for pace (429 with a short Retry-After) is sent again, at most twice (lib/rateLimit.ts);
    // the same read asked for by several screens at once is one request (lib/coalesce.ts; a write ends that sharing).
    const transport = withProtocol(withReadCoalescing(withRateLimitRetry(withBrowserSession(opts.fetchFn ?? ((input, init) => fetch(input, init))))));
    // Age hub timestamps against the hub's clock, including responses through the SDK.
    const timed = async (input: string, init?: RequestInit) => {
      const res = await transport(input, init);
      const hubDate = Date.parse(res.headers.get('Date') ?? '');
      if (!Number.isNaN(hubDate)) this.offsetMs = hubDate - Date.now();
      return res;
    };
    // Every request leaves through here (req, sdkCall and the SDK's own calls), so this is where a
    // write drops the shared reads: before it is sent, and again once it settles, so a read that
    // started while the write was in flight is not reused afterwards.
    this.fetchFn = (input, init) => {
      if (!isWrite(init?.method)) return timed(input, init);
      this.dropShared();
      return timed(input, init).finally(() => this.dropShared());
    };
    this.sdk = new OneMind({ baseUrl: new URL(this.base || '/', globalThis.location?.origin ?? 'http://localhost').href, token: opts.token, feedKey: opts.token ? undefined : csrfToken(), fetch: (input, init) => this.fetchFn(String(input), init), retries: 1, stepUp: getPasskey, stepUpVerification: askVerification, boxCode: askBoxCode });
  }

  /**
   * `shape` is what a 2xx body must be. Anything else (an HTML page from a proxy
   * or SPA fallback, an empty body, the wrong JSON type) is an error, not data.
   */
  private async req<T>(method: string, path: string, body?: unknown, shape: 'object' | 'array' | 'text' = 'object', stepUpGrant?: string, csrf?: string, signal?: AbortSignal): Promise<T> {
    let res: Response;
    try {
      // The SDK's JSON-only call cannot decode text/plain logs; reuse its authenticated
      // transport directly for that one route rather than invent another token provider.
      const fetchFn = shape === 'text' ? this.sdk.fetchImpl : this.fetchFn;
      res = await fetchFn(shape === 'text' ? this.sdk.baseUrl + path : this.base + path, {
        method,
        ...(signal ? { signal, cache: 'no-store' } : {}),
        headers: {
          Accept: shape === 'text' ? 'text/plain' : 'application/json',
          ...bearer(this.token),
          ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}),
          ...(shape === 'text' ? await this.sdk.authHeader() : {}),
          ...(stepUpGrant ? { [STEP_UP_HEADER]: stepUpGrant } : {}),
          ...(csrf ? { [CSRF_HEADER]: csrf } : {}),
        },
        body: body !== undefined ? JSON.stringify(body) : undefined,
      });
    } catch (e) {
      throw new ApiError(0, 'network', e instanceof Error ? e.message : 'Network error');
    }
    const text = await res.text();
    let data: unknown = undefined;
    if (text) {
      try {
        data = JSON.parse(text);
      } catch {
        data = undefined;
      }
    }
    if (!res.ok) {
      // D-028: an owner change the hub wants confirmed with a passkey (a proven key once the household has
      // one). Confirm it in place, bound to this exact change, and send it once more with the grant.
      const step = !stepUpGrant && method !== 'GET' ? stepUpIn(res.status, data) : undefined;
      if (step) return this.req<T>(method, path, body, shape, await this.stepUp(step));
      if (isErrorBody(data)) {
        const details = (data as { details?: unknown }).details;
        throw new ApiError(res.status, data.error, data.message, data.reason, Array.isArray(details) ? details : undefined);
      }
      const code = res.status === 401 ? 'unauthenticated' : res.status === 404 ? 'not_found' : 'unknown';
      throw new ApiError(res.status, code, `HTTP ${res.status}`);
    }
    if (res.status === 204) return undefined as T;
    if (shape === 'text') {
      if (!res.headers.get('Content-Type')?.startsWith('text/plain')) throw new ApiError(res.status, 'unknown', 'Unexpected response from the hub');
      return text as T;
    }
    const valid =
      shape === 'array' ? Array.isArray(data) : typeof data === 'object' && data !== null && !Array.isArray(data);
    if (!valid) throw new ApiError(res.status, 'unknown', 'Unexpected response from the hub');
    return data as T;
  }

  /** options -> the browser's passkey prompt -> verify (the SDK's shared helper); SDK errors read as ApiError. */
  private async stepUp(step: StepUpRequest): Promise<string> {
    try { return await completeStepUp(this.sdk, step, getPasskey, { boxCode: askBoxCode, verification: askVerification }); }
    catch (e) {
      if (e instanceof OneMindError) throw new ApiError(e.status, KNOWN_CODES.has(e.code) || e.code === 'network' ? e.code as ApiError['code'] : 'unknown', e.message, e.reason, e.details && [...e.details]);
      throw e;
    }
  }

  hubOffsetMs() {
    return this.offsetMs;
  }
  healthz() {
    return this.req<{ ok: boolean }>('GET', '/healthz');
  }
  instanceName() {
    return this.req<{ name: string }>('GET', '/v1/instance/name');
  }
  instanceAddress() {
    return this.req<components['schemas']['InstanceAddress']>('GET', '/v1/instance/address');
  }
  devLayer() {
    return this.req<components['schemas']['DevLayer']>('GET', '/v1/instance/dev-layer');
  }
  instance() {
    return this.req<Instance>('GET', '/v1/instance');
  }
  /** One PUT, never retried; the key makes an unseen retry by the person replay the same action. */
  renameInstance(name: string) {
    return this.sdkCall<Action>('PUT', '/v1/instance/name', { name, idempotency_key: uuidv4() });
  }
  nodes() {
    return this.req<NodeRecord[]>('GET', '/v1/nodes', undefined, 'array');
  }
  node(nodeId: string) {
    return this.req<NodeRecord>('GET', `/v1/nodes/${encodeURIComponent(nodeId)}`);
  }
  apps() {
    return this.req<CatalogApp[]>('GET', '/v1/apps', undefined, 'array');
  }
  /**
   * POST /v1/actions with the outcome rules every request shares: a lost reply (network, 408,
   * 5xx or an unreadable 2xx) is outcome_unknown, so the caller keeps the idempotency key and a
   * retry cannot file a second action; any other 4xx is a clear refusal. A reply only counts when
   * it is the action that was asked for (type, key, state, expiry, plus the caller's own checks).
   */
  private async fileAction(body: { type: string; params: unknown; idempotency_key: string; expires_at: string }, matches: (a: Action) => boolean): Promise<Action> {
    const ambiguous = () => new ApiError(0, 'outcome_unknown', 'The request may have been recorded, but the gateway did not return a complete matching action. Retry to confirm it.');
    let action: Action;
    try { action = await this.sdkCall<Action>('POST', '/v1/actions', body); }
    catch (e) {
      if (!(e instanceof ApiError) || e.status === 0 || e.status === 408 || e.status >= 500 || (e.status >= 200 && e.status < 300)) throw ambiguous();
      throw e;
    }
    const states = new Set(['requested', 'awaiting_approval', 'accepted', 'dispatched', 'succeeded', 'failed', 'outcome_unknown', 'expired', 'cancelled']);
    if (typeof action.id !== 'string' || !action.id || (action.type as string) !== body.type || !states.has(action.state) || !action.params || typeof action.params !== 'object' || action.idempotency_key !== body.idempotency_key || !Number.isFinite(Date.parse(action.expires_at))) throw ambiguous();
    if (action.progress && (typeof action.progress.step !== 'string' || !Number.isFinite(action.progress.pct) || action.progress.pct < 0 || action.progress.pct > 100)) throw ambiguous();
    if (!matches(action)) throw ambiguous();
    return action;
  }
  createAction(req: ActionRequest) {
    return this.fileAction(req, (action) => {
      if (action.params.app_id !== req.params.app_id) return false;
      if (req.params.app_id === undefined && action.params.name !== req.params.name) return false;
      const settings = action.params.settings;
      if (req.params.settings && (
        !settings || typeof settings !== 'object' || Array.isArray(settings)
        || Object.keys(settings).length !== Object.keys(req.params.settings).length
        || Object.entries(req.params.settings).some(([key, value]) => (settings as Record<string, unknown>)[key] !== value)
      )) return false;
      return !req.plan_sha256 || action.plan_sha256 === req.plan_sha256;
    });
  }
  private async sdkCall<T>(method: 'GET' | 'POST' | 'PUT' | 'PATCH', path: string, body?: unknown, shape: boolean | 'empty' | 'empty-or-object' = false, headers?: Record<string, string>, retry?: boolean): Promise<T> {
    try {
      const value = await this.sdk.call<T>({ method, path, body, ...(headers ? { headers } : {}), ...(retry !== undefined ? { retry } : {}) });
      const object = !!value && typeof value === 'object';
      const valid = shape === 'empty' ? value === undefined
        : shape === 'empty-or-object' ? value === undefined || (object && !Array.isArray(value))
          : object && Array.isArray(value) === shape;
      if (!valid) throw new ApiError(200, 'unknown', 'Unexpected response from the hub');
      return value;
    }
    catch (e) {
      if (e instanceof OneMindError) {
        const fallback = e.status === 401 ? 'unauthenticated' : 'unknown';
        const code = KNOWN_CODES.has(e.code) || e.code === 'network' ? e.code as ApiError['code'] : fallback;
        throw new ApiError(e.status, code, e.message, e.reason, e.details && [...e.details], e.retryAfterS);
      }
      throw e;
    }
  }
  meshView() { return this.sdkCall<MeshView>('GET', '/v1/mesh'); }
  fabricSummary() { return this.sdkCall<FabricSummary>('GET', '/v1/fabric'); }
  tlsInfo() { return this.sdkCall<TlsInfo>('GET', '/v1/tls'); }
  caCertUrl(format: 'der' | 'pem') { return `${this.base}/v1/tls/ca.crt?format=${format}`; }
  /** One POST, never retried: a second ticket would be a second live join code. The code is returned once. */
  async createJoinTicket(role: 'worker' | 'leaf') {
    const t = await this.sdkCall<JoinTicket>('POST', '/v1/fabric/join-tickets', { role });
    if (typeof t.ticket_id !== 'string' || t.role !== role || typeof t.qr_payload !== 'string' || typeof t.hub_ca_sha256 !== 'string' || !Number.isFinite(Date.parse(t.expires_at)) || typeof t.one_time?.join_code !== 'string') throw new ApiError(201, 'unknown', 'Invalid gateway join ticket');
    return t;
  }
  /** The declared v2 phone payload is used as returned, after checking its kind and expiry. */
  async createPhoneJoinTicket(): Promise<PhonePairing | undefined> {
    let ticket: components['schemas']['JoinTicketIssued'];
    try {
      ticket = await this.sdkCall('POST', '/v1/fabric/join-tickets', { role: 'phone' } satisfies Pick<components['schemas']['TicketRequest'], 'role'>);
    } catch (e) {
      if (e instanceof ApiError && (e.status === 404 || e.status === 422)) return undefined;
      throw e;
    }
    if (typeof ticket.qr_payload_v2 !== 'string' || ticket.role !== 'phone') return undefined;
    const qr = parseJoinQR(ticket.qr_payload_v2);
    if (qr.version !== 2 || qr.kind !== 'phone' || qr.code !== ticket.one_time?.join_code || !Number.isFinite(Date.parse(ticket.expires_at))) {
      throw new ApiError(201, 'unknown', 'Invalid gateway phone pairing ticket');
    }
    return { payload: ticket.qr_payload_v2, code: qr.code, expiresAt: ticket.expires_at, ticketId: ticket.ticket_id };
  }
  async phonePaired(pairing: PhonePairing): Promise<boolean> {
    const tickets = await this.sdkCall<Array<{ ticket_id: string; role: string; expires_at: string; used_at: string | null; revoked: boolean }>>('GET', '/v1/fabric/join-tickets', undefined, true);
    return tickets.some((t) => t.role === 'phone' && !t.revoked && !!t.used_at
      && (pairing.ticketId ? t.ticket_id === pairing.ticketId : t.expires_at === pairing.expiresAt));
  }
  watchEvents(onEvent: (type: string) => void, signal: AbortSignal) {
    return this.sdk.events.subscribe({ signal }, (e) => onEvent(e.type)).catch((e: unknown) => {
      if (signal.aborted) return;
      if (e instanceof OneMindError) throw new ApiError(e.status, KNOWN_CODES.has(e.code) || e.code === 'network' ? e.code as ApiError['code'] : 'unknown', e.message, e.reason);
      throw e;
    });
  }
  backupsStatus() { return this.sdkCall<Record<string, unknown>>('GET', '/v1/backups/status'); }
  osUpdates() { return this.sdkCall<Record<string, unknown>>('GET', '/v1/os/updates'); }
  about() { return this.req<AboutBox>('GET', '/v1/os/about'); }
  ups() { return this.sdkCall<UpsStatus>('GET', '/v1/system/ups'); }
  position() { return this.sdkCall<BoxPosition>('GET', '/v1/system/position'); }
  plugins() { return this.sdkCall<PluginInfo[]>('GET', '/v1/plugins', undefined, true); }
  pluginSigningKeys() { return this.sdkCall<components["schemas"]["SigningKeys"]>('GET', '/v1/plugin-trust/keys'); }
  requestPluginSigningKey(body: PluginKeyInput) { return this.sdkCall<components["schemas"]["Action"]>('POST', '/v1/plugin-trust/keys/requests', body); }
  revokePluginSigningKey(keyId: string, body: PluginKeyRevokeInput) { return this.sdkCall<components["schemas"]["Action"]>('POST', `/v1/plugin-trust/keys/${encodeURIComponent(keyId)}/revoke`, body); }
  machines() { return this.req<MachineRecord[]>('GET', '/v1/machines', undefined, 'array'); }
  machineCapabilities() { return this.req<MachineCapabilities>('GET', '/v1/machines/capabilities'); }
  machineSnapshots(name: string) { return this.req<MachineSnapshot[]>('GET', `/v1/machines/${encodeURIComponent(name)}/snapshots`, undefined, 'array'); }
  appPlan(id: string) { return this.sdkCall<PlanPreview>('GET', `/v1/apps/${encodeURIComponent(id)}/plan`); }
  previewAction(type: ActionType, params: AppParams) { return this.sdkCall<PlanPreview>('POST', '/v1/plans', { type, params }); }
  appReleases(id: string) { return this.sdkCall<AppReleases>('GET', `/v1/apps/${encodeURIComponent(id)}/releases`); }
  async voiceCommand(clip: Blob, labels: string[]) {
    const bytes = new Uint8Array(await new Promise<ArrayBuffer>((resolve, reject) => {
      const read = new FileReader();
      read.onload = () => resolve(read.result as ArrayBuffer);
      read.onerror = () => reject(read.error);
      read.readAsArrayBuffer(clip);
    }));
    let binary = '';
    for (let i = 0; i < bytes.length; i += 0x8000) binary += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
    const body = { audio_base64: btoa(binary), labels } satisfies components['schemas']['VoiceCommandRequest'];
    const out = await this.sdkCall<components['schemas']['VoiceCommandResponse']>('POST', '/v1/voice/command', body, false, { 'Idempotency-Key': uuidv4() }, false);
    return out.text;
  }
  async appSettings(id: string) {
    const raw = await this.sdkCall<operations['apps.settings']['responses'][200]['content']['application/json']>('GET', `/v1/apps/${encodeURIComponent(id)}/settings`);
    if (!raw || typeof raw !== 'object' || !('fields' in raw) || !Array.isArray(raw.fields) || !('values' in raw)) throw new ApiError(200, 'unknown', 'Invalid gateway settings');
    for (const f of raw.fields) {
      if (!f || typeof f !== 'object' || typeof f.name !== 'string' || !['string', 'integer', 'number', 'boolean'].includes(f.type) || (f.enum !== undefined && (!Array.isArray(f.enum) || f.enum.some((v: unknown) => !['string', 'number', 'boolean'].includes(typeof v))))) throw new ApiError(200, 'unknown', 'Invalid gateway settings field');
    }
    if (raw.values !== null && (typeof raw.values !== 'object' || Array.isArray(raw.values) || Object.values(raw.values).some((v) => !['string', 'number', 'boolean'].includes(typeof v)))) throw new ApiError(200, 'unknown', 'Invalid gateway setting values');
    return raw as AppSettings;
  }
  // ---- §12.22 app store depth (#57). The SDK types these bodies as unknown, so each is checked here.
  async appDependencies(id: string) {
    const raw = await this.sdkCall<AppDependencies>('GET', `/v1/apps/${encodeURIComponent(id)}/dependencies`);
    const okChoice = (c: AppDependencies['requires'][number]['choices'][number]) => !!c && typeof c.id === 'string' && typeof c.installed === 'boolean' && typeof c.in_catalog === 'boolean';
    if (!Array.isArray(raw.requires) || !Array.isArray(raw.dependents) || raw.requires.some((r) => !r || typeof r.id !== 'string' || !Array.isArray(r.choices) || !r.choices.every(okChoice)) || raw.dependents.some((d) => !d || typeof d.id !== 'string')) throw new ApiError(200, 'unknown', 'Invalid gateway dependencies');
    return raw;
  }
  async openBrowser(appId: string) { return checkBrowser(await this.sdkCall<BrowserSession>('POST', `/v1/browsers/${encodeURIComponent(appId)}/session`), appId); }
  async closeBrowser(appId: string) { return checkBrowser(await this.sdkCall<BrowserSession>('POST', `/v1/browsers/${encodeURIComponent(appId)}/session/close`), appId); }
  resetBrowserProfile(appId: string) { return this.sdkCall<Action>('POST', `/v1/browsers/${encodeURIComponent(appId)}/profile/reset`); }
  agent(name: string) { return this.req<AgentView>('GET', `/v1/agents/${encodeURIComponent(name)}`); }
  setAgentBudget(name: string, budgetPerDay: number) { return this.req<AgentView>('PUT', `/v1/agents/${encodeURIComponent(name)}/budget`, { budget_per_day: budgetPerDay }); }
  cancelAgent(name: string) { return this.req<AgentCancelled>('POST', `/v1/agents/${encodeURIComponent(name)}/cancel`, {}); }
  resumeAgent(name: string) { return this.req<AgentView>('POST', `/v1/agents/${encodeURIComponent(name)}/resume`, {}); }
  agentNatsKey(name: string) { return this.req<AgentNatsKey>('GET', `/v1/agents/${encodeURIComponent(name)}/nats-key`); }
  setAgentNatsKey(name: string, nkey: string) { return this.req<AgentNatsKey>('PUT', `/v1/agents/${encodeURIComponent(name)}/nats-key`, { nkey }); }
  removeAgentNatsKey(name: string) { return this.req<AgentNatsKey>('DELETE', `/v1/agents/${encodeURIComponent(name)}/nats-key`); }
  plugin(id: string) { return this.req<PluginInfo>('GET', `/v1/plugins/${encodeURIComponent(id)}`); }
  pluginSettings(id: string) { return this.req<PluginSettingsView>('GET', `/v1/plugins/${encodeURIComponent(id)}/settings`); }
  requestPluginSettings(id: string, body: PluginSettingsBody) { return this.req<Action>('POST', `/v1/plugins/${encodeURIComponent(id)}/settings`, body); }
  pluginTools(id: string) { return this.req<Array<Record<string, unknown>>>('GET', `/v1/plugins/${encodeURIComponent(id)}/tools`, undefined, 'array'); }
  bridge(id: string) { return this.req<BridgeStatus>('GET', `/v1/bridges/${encodeURIComponent(id)}`); }
  resumeBridge(id: string) { return this.req<BridgeStatus>('POST', `/v1/bridges/${encodeURIComponent(id)}/resume`, {}); }
  source(id: string) { return this.req<CommunitySource>('GET', `/v1/sources/${encodeURIComponent(id)}`); }
  customApp(id: string) { return this.req<CustomApp>('GET', `/v1/custom-apps/${encodeURIComponent(id)}`); }
  appCredentials(id: string) { return this.req<AppCredentials>('GET', `/v1/apps/${encodeURIComponent(id)}/credentials`); }
  appOwnerOverride(id: string) { return this.req<Record<string, unknown>>('GET', `/v1/apps/${encodeURIComponent(id)}/owner-override`); }
  alertById(id: string) { return this.req<W.AlertInfo>('GET', `/v1/alerts/${encodeURIComponent(id)}`); }
  async clearAppSession() { await this.req<void>('DELETE', '/v1/auth/app-session'); }
  pushRegistrations() { return this.req<PushRegistration[]>('GET', '/v1/push/registrations', undefined, 'array'); }
  async removePushRegistration(deviceId: string) { await this.req<void>('DELETE', `/v1/push/registrations/${encodeURIComponent(deviceId)}`); }
  joinTickets() { return this.req<JoinTicketRow[]>('GET', '/v1/fabric/join-tickets', undefined, 'array'); }
  async revokeJoinTicket(ticketId: string) { await this.req<void>('DELETE', `/v1/fabric/join-tickets/${encodeURIComponent(ticketId)}`); }
  async openAppSession() {
    await this.req<void>('POST', '/v1/auth/app-session');
  }
  async appHostPorts(id: string) {
    const raw = await this.sdkCall<AppHostPorts>('GET', `/v1/apps/${encodeURIComponent(id)}/host-ports`);
    const port = (p: { port: number; protocol: string }) => !!p && Number.isInteger(p.port) && typeof p.protocol === 'string';
    if (!Array.isArray(raw.declared) || !Array.isArray(raw.conflicts) || !raw.declared.every(port) || !raw.conflicts.every((c) => port(c) && typeof c.with === 'string')) throw new ApiError(200, 'unknown', 'Invalid gateway host ports');
    return raw;
  }
  async sources() {
    const raw = await this.sdkCall<CommunitySource[]>('GET', '/v1/sources', undefined, true);
    if (raw.some((s) => !s || typeof s.id !== 'string' || typeof s.name !== 'string' || typeof s.commit !== 'string' || !Array.isArray(s.apps) || !Array.isArray(s.errors))) throw new ApiError(200, 'unknown', 'Invalid gateway sources');
    return raw;
  }
  requestSourceAdd(params: SourceAddParams, key: { idempotency_key: string; expires_at: string }) {
    return this.fileAction({ type: 'source.add', params, ...key }, (action) => {
      const got = action.params as unknown as Record<string, unknown>;
      return Object.keys(got).length === 3 && got.name === params.name && got.url === params.url && got.commit === params.commit
        && Date.parse(action.expires_at) === Date.parse(key.expires_at);
    });
  }
  async customApps() {
    const raw = await this.sdkCall<CustomApp[]>('GET', '/v1/custom-apps', undefined, true);
    if (raw.some((a) => !a || typeof a.app_id !== 'string' || typeof a.url !== 'string' || typeof a.status !== 'string' || !Array.isArray(a.revisions))) throw new ApiError(200, 'unknown', 'Invalid gateway custom apps');
    return raw;
  }
  /** One POST, never retried: each call fetches a repository and may record a revision. */
  async planCustomApp(body: { url: string; ref: string }) {
    const raw = await this.sdkCall<CustomPlan>('POST', '/v1/custom-apps/plan', body, false, undefined, false);
    if ((raw.verdict !== 'ready' && raw.verdict !== 'blocked') || !Array.isArray(raw.problems) || !Array.isArray(raw.notes) || typeof raw.commit !== 'string' || (raw.verdict === 'ready' && (typeof raw.app_id !== 'string' || !raw.action_type))) throw new ApiError(200, 'unknown', 'Invalid gateway custom app plan');
    return raw;
  }
  async rollbackCustomApp(appId: string, revision?: number) {
    const raw = await this.sdkCall<CustomRollbackPlan>('POST', `/v1/custom-apps/${encodeURIComponent(appId)}/rollback`, revision === undefined ? {} : { revision }, false, undefined, false);
    if (raw.app_id !== appId || !Number.isInteger(raw.to_revision) || !Number.isInteger(raw.from_revision) || raw.action_type !== 'app.update') throw new ApiError(200, 'unknown', 'Invalid gateway rollback plan');
    return raw;
  }
  /** One POST, never retried: each call looks images up and records a revision. */
  async planCompose(body: { app_id: string; name?: string; compose: string }) {
    return this.checkedPlan(await this.sdkCall<DeployPlan>('POST', '/v1/deploy/compose/plan', body, false, undefined, false), 'compose');
  }
  async planHelm(body: { app_id: string; name?: string; chart: string; version: string; repo?: string }) {
    return this.checkedPlan(await this.sdkCall<DeployPlan>('POST', '/v1/deploy/helm/plan', body, false, undefined, false), 'helm');
  }
  async planImage(body: { image: string; app_id?: string; name?: string; port?: number }) {
    return this.checkedPlan(await this.sdkCall<DeployPlan>('POST', '/v1/deploy/image/plan', body, false, undefined, false), 'image');
  }
  private checkedPlan(raw: DeployPlan, source: 'compose' | 'helm' | 'image') {
    const facts = raw.facts;
    if (raw.source !== source || (raw.verdict !== 'ready' && raw.verdict !== 'blocked') || !Array.isArray(raw.problems) || !Array.isArray(raw.notes) || !Array.isArray(raw.warnings) || !Array.isArray(raw.refusals)
      || (raw.verdict === 'ready' && (typeof raw.app_id !== 'string' || !raw.action_type))
      || !facts || !Array.isArray(facts.workloads) || !Array.isArray(facts.services) || !Array.isArray(facts.storage)) throw new ApiError(200, 'unknown', 'Invalid gateway app plan');
    return raw;
  }
  async kit(id: string) {
    const raw = await this.sdkCall<Kit>('GET', `/v1/kits/${encodeURIComponent(id)}`, undefined, false);
    if (!raw || raw.id !== id || !Array.isArray(raw.apps)) throw new ApiError(200, 'unknown', 'Invalid gateway kit');
    return raw;
  }
  async installKit(id: string, apps?: string[]) {
    const raw = await this.sdkCall<Action>('POST', `/v1/kits/${encodeURIComponent(id)}/install`, apps ? { apps } : {}, false, { 'Idempotency-Key': uuidv4() }, false);
    if (raw.type !== 'kit.install' || typeof raw.id !== 'string') throw new ApiError(200, 'unknown', 'Invalid gateway kit request');
    return raw;
  }
  async kits() {
    const raw = await this.sdkCall<Kit[]>('GET', '/v1/kits', undefined, true);
    if (!Array.isArray(raw) || raw.some((k) => !k || typeof k.id !== 'string' || typeof k.name !== 'string' || !Array.isArray(k.apps) || k.apps.some((m) => !m || typeof m.id !== 'string' || typeof m.status !== 'string'))) throw new ApiError(200, 'unknown', 'Invalid gateway kits');
    return raw;
  }
  // ---- app secrets (§12.1 sealed input, §12.18). The SDK types these bodies as unknown, so each is checked here.
  async appSecrets(id: string) {
    const raw = await this.sdkCall<AppSecrets>('GET', `/v1/apps/${encodeURIComponent(id)}/secrets`);
    const okKey = (k: AppSecrets['secrets'][number]['keys'][number]) => !!k && typeof k.key === 'string' && typeof k.set === 'boolean' && typeof k.required === 'boolean' && (k.source === 'owner' || k.source === 'generated');
    if (raw.app_id !== id || !Array.isArray(raw.secrets) || !Array.isArray(raw.missing_required) || raw.secrets.some((d) => !d || typeof d.name !== 'string' || !Array.isArray(d.keys) || !d.keys.every(okKey))) throw new ApiError(200, 'unknown', 'Invalid gateway secrets');
    return raw;
  }
  async secretsPublicKey() {
    const raw = await this.sdkCall<SecretsPublicKey>('GET', '/v1/secrets/public-key');
    if (raw.alg !== 'X25519' || raw.sealed_alg !== 'X25519-AES256GCM' || typeof raw.key !== 'string' || typeof raw.key_id !== 'string') throw new ApiError(200, 'unknown', 'Invalid gateway secrets key');
    return raw;
  }
  async requestSecretsChange(id: string, body: SecretsChangeBody, key: { idempotency_key: string; expires_at: string }) {
    const ambiguous = () => new ApiError(0, 'outcome_unknown', 'The request may have been recorded, but the gateway did not return it. Check Approvals before sending it again.');
    let action: Action;
    try { action = await this.sdkCall<Action>('POST', `/v1/apps/${encodeURIComponent(id)}/secrets`, { ...body, expires_at: key.expires_at }, false, { 'Idempotency-Key': key.idempotency_key }); }
    catch (e) {
      if (!(e instanceof ApiError) || e.status === 0 || e.status === 408 || e.status >= 500 || (e.status >= 200 && e.status < 300)) throw ambiguous();
      throw e;
    }
    if (typeof action.id !== 'string' || !action.id || (action.type as string) !== 'app.configure' || action.params?.app_id !== id || action.idempotency_key !== key.idempotency_key) throw ambiguous();
    return action;
  }
  appLogs(id: string) { return this.req<string>('GET', `/v1/apps/${encodeURIComponent(id)}/logs?tail=200`, undefined, 'text'); }
  /** GET /v1/actions is paged (newest first). The newest page plus every request still waiting for a decision,
   *  so an old pending request never drops out of Approvals behind newer finished ones. */
  async actions() {
    const [recent, waiting] = await Promise.all([
      this.req<Action[]>('GET', '/v1/actions?limit=500', undefined, 'array'),
      this.req<Action[]>('GET', '/v1/actions?state=awaiting_approval&limit=500', undefined, 'array'),
    ]);
    const seen = new Set(recent.map((a) => a.id));
    return [...recent, ...waiting.filter((a) => !seen.has(a.id))];
  }
  action(id: string) {
    return this.req<Action>('GET', `/v1/actions/${encodeURIComponent(id)}`);
  }
  /** A raw approve; callers without a body can still complete a sign-in check in place. */
  async approve(id: string, body?: ApproveBody): Promise<Action> {
    const path = `/v1/actions/${encodeURIComponent(id)}/approve`;
    if (body !== undefined) return this.sdkCall<Action>('POST', path, body, false, undefined, false);
    try { return await this.sdkCall<Action>('POST', path, undefined, false, undefined, false); }
    catch (error) {
      if (!(error instanceof ApiError) || error.reason !== 'step_up_required') throw error;
      return approveWithStepUp(this, { id }, { forceProof: true });
    }
  }
  approveOptions(id: string, body: Partial<components['schemas']['ApprovalOptionsBody']> = {}) {
    return this.sdkCall<ApproveOptions>('POST', `/v1/actions/${encodeURIComponent(id)}/approve-options`, body, false, undefined, false);
  }
  deny(id: string) {
    return this.req<Action>('POST', `/v1/actions/${encodeURIComponent(id)}/deny`);
  }

  // ---- §12 routes (see wiring.ts). One method per route. -------------------------------------------
  loginOptions() {
    return this.sdkCall<W.WebAuthnOptions>('POST', '/v1/auth/login/options', {});
  }
  loginPassword(b: { username: string; password: string; totp?: string }) {
    return this.sdkCall<W.LoginResult>('POST', '/v1/auth/login', { ...b, client: 'browser', client_name: 'dashboard' } satisfies components['schemas']['LoginBody']);
  }
  loginPasskey(credential: Record<string, unknown>) {
    return this.sdkCall<W.LoginResult>('POST', '/v1/auth/login', { passkey: credential, client: 'browser', client_name: 'dashboard' } satisfies components['schemas']['LoginBody']);
  }
  setup(setupToken: string, b: { username: string; display_name: string; password: string }) {
    return this.sdkCall<W.LoginResult>('POST', '/v1/auth/setup', { ...b, client: 'browser' } satisfies components['schemas']['SetupBody'], false, { Authorization: `Bearer ${setupToken}` });
  }
  setupStatus = () => this.sdkCall<components['schemas']['SetupStatus']>('GET', '/v1/auth/setup/status');
  setupOptions = () => this.sdkCall<components['schemas']['BoxChallenge']>('POST', '/v1/auth/setup/options', {});
  setupAtBox = (body: Omit<components['schemas']['SetupBody'], 'client'>) => this.sdkCall<W.LoginResult>('POST', '/v1/auth/setup', { ...body, client: 'browser' });
  kioskScreen = () => this.sdkCall<components['schemas']['KioskScreen']>('GET', '/v1/instance/kiosk/screen');
  setupKit = () => this.sdkCall<components['schemas']['SetupKit']>('POST', '/v1/auth/setup/kit', {});
  finishSetup = (body: components['schemas']['SetupFinishBody']) => this.sdkCall<void>('POST', '/v1/auth/setup/finish', body, 'empty');
  recoveryOptions = (body: components['schemas']['RecoveryOptionsBody']) => this.sdkCall<components['schemas']['BoxChallenge']>('POST', '/v1/auth/recovery/options', body);
  resetPasswordAtBox = (body: components['schemas']['RecoveryResetBody']) => this.sdkCall<components['schemas']['RecoveryReset']>('POST', '/v1/auth/recovery/reset', body);
  enrol(b: { code: string; username?: string; password: string }) {
    return this.sdkCall<W.LoginResult>('POST', '/v1/auth/enrol', { ...b, client: 'browser' } satisfies components['schemas']['EnrolBody']);
  }
  /** The one-time code the box's rescue screen shows (D-028). */
  redeemBoxCode = (code: string) => this.sdkCall<W.LoginResult>('POST', '/v1/auth/recovery/kit/redeem', { code, client: 'browser' } satisfies components['schemas']['KitRedeemBody']);
  me() {
    return this.sharedRead('me', 3000, () => this.sdkCall<W.Me>('GET', '/v1/me'));
  }
  updateIdentityEmail = async (email: string | null) => { await this.sdkCall<unknown>('PATCH', '/v1/me', { email } satisfies components['schemas']['MePatchBody']); };
  emailOptions = () => this.sdkCall<components['schemas']['BoxChallenge']>('POST', '/v1/auth/email/options', {});
  verifyIdentityEmail = (body: components['schemas']['EmailCodeBody']) => this.sdkCall<void>('POST', '/v1/auth/email/verify', body, 'empty');
  /** #1281: send the current password; once the box has passkeys the SDK completes the named step-up in place. */
  setupTotp = (body: { password?: string } = {}) => this.sdkCall<components['schemas']['TotpSetup']>('POST', '/v1/auth/totp/setup', body);
  /** #1735: with recovery_codes the hub answers once with ten single-use recovery codes; without, 204 as before. */
  /** A hub from before #1735 answers 204 either way, so the codes are optional here. */
  confirmTotp = (body: components['schemas']['TotpConfirmBody']) => this.sdkCall<components['schemas']['TotpRecoveryCodes'] | void>('POST', '/v1/auth/totp/confirm', body, body.recovery_codes ? 'empty-or-object' : 'empty');
  /** #1735: a new set of recovery codes; the old set stops working. */
  newTotpRecoveryCodes = (body: components['schemas']['PasswordOnlyBody']) => this.sdkCall<components['schemas']['TotpRecoveryCodes']>('POST', '/v1/auth/totp/recovery-codes', body);
  disableTotp = (body: components['schemas']['PasswordOnlyBody']) => this.sdkCall<void>('POST', '/v1/auth/totp/disable', body, 'empty');
  changePassword = (body: components['schemas']['PasswordBody']) => this.sdkCall<void>('POST', '/v1/auth/password', body, 'empty');
  async logout(csrf?: string) {
    await this.req<void>('POST', '/v1/auth/logout', {}, 'object', undefined, csrf);
  }
  async lockSession(csrf?: string) {
    await this.req<void>('POST', '/v1/auth/session/lock', undefined, 'object', undefined, csrf);
  }
  sessions() {
    return this.req<W.SessionInfo[]>('GET', '/v1/auth/sessions', undefined, 'array');
  }
  async revokeSession(id: string) {
    await this.req<void>('DELETE', `/v1/auth/sessions/${encodeURIComponent(id)}`);
  }
  passkeys() {
    return this.req<W.PasskeyInfo[]>('GET', '/v1/auth/passkeys', undefined, 'array');
  }
  passkeyRegisterOptions() {
    return this.sdkCall<W.PasskeyRegisterOptions>('POST', '/v1/auth/passkeys/register/options', {});
  }
  passkeyRegister(credential: Record<string, unknown>, label?: string, boxCode?: string) {
    return this.sdkCall<W.PasskeyInfo>('POST', '/v1/auth/passkeys/register', { credential, label, box_code: boxCode } satisfies components['schemas']['PasskeyRegisterBody']);
  }
  async deletePasskey(id: string) {
    await this.req<void>('DELETE', `/v1/auth/passkeys/${encodeURIComponent(id)}`);
  }
  agents() {
    return this.req<W.AgentInfo[]>('GET', '/v1/agents', undefined, 'array');
  }
  users() {
    return this.req<W.UserInfo[]>('GET', '/v1/users', undefined, 'array');
  }
  createUser(body: components['schemas']['UserCreateBody'] & { role: W.PersonRole }) {
    return this.sdkCall<W.UserCreated>('POST', '/v1/users', body);
  }
  reissueInvite = (userId: string) => this.sdkCall<components['schemas']['Action']>('POST', `/v1/users/${encodeURIComponent(userId)}/invite`);
  claimInvite = (actionId: string) => this.sdkCall<W.UserCreated>('POST', `/v1/users/invites/${encodeURIComponent(actionId)}/claim`, undefined, false, undefined, false);
  updateUser(id: string, b: { display_name?: string; role?: W.PersonRole }) {
    return this.req<W.UserInfo>('PATCH', `/v1/users/${encodeURIComponent(id)}`, b);
  }
  disableUser(id: string) {
    return this.req<W.UserInfo>('POST', `/v1/users/${encodeURIComponent(id)}/disable`, {});
  }
  familyProfile(id: string) {
    return this.req<W.FamilyProfile>('GET', `/v1/family/profiles/${encodeURIComponent(id)}`);
  }
  tokens() {
    return this.req<W.TokenInfo[]>('GET', '/v1/tokens', undefined, 'array');
  }
  createToken(b: { name: string; principal?: 'self' | { kind: 'agent'; id: string }; expires_in_days?: number }) {
    return this.req<W.TokenCreated>('POST', '/v1/tokens', b);
  }
  rotateToken(id: string, graceS = 0) {
    return this.req<W.TokenCreated>('POST', `/v1/tokens/${encodeURIComponent(id)}/rotate`, { grace_s: graceS });
  }
  async revokeToken(id: string) {
    await this.req<void>('DELETE', `/v1/tokens/${encodeURIComponent(id)}`);
  }
  notifications(o: { unread?: boolean; limit?: number; signal?: AbortSignal } = {}) {
    const q = new URLSearchParams();
    if (o.unread) q.set('unread', 'true');
    q.set('limit', String(o.limit ?? 100));
    const read = () => this.req<W.NotificationItem[]>('GET', `/v1/notifications?${q}`, undefined, 'array', undefined, undefined, o.signal);
    return o.signal ? read() : this.sharedRead(`notifications?${q}`, 2000, read);
  }
  markRead(id: string) {
    return this.req<W.NotificationItem>('POST', `/v1/notifications/${encodeURIComponent(id)}/read`, {});
  }
  markAllRead() {
    return this.req<{ marked: number }>('POST', '/v1/notifications/read-all', {});
  }
  notificationSummary(signal?: AbortSignal) {
    return signal ? this.req<NotificationSummary>('GET', '/v1/notifications/summary', undefined, 'object', undefined, undefined, signal)
      : this.sdkCall<NotificationSummary>('GET', '/v1/notifications/summary');
  }
  channels() {
    return this.req<W.ChannelInfo[]>('GET', '/v1/notifications/channels', undefined, 'array');
  }
  createChannel(b: W.ChannelInput) {
    return this.req<W.ChannelInfo>('POST', '/v1/notifications/channels', b);
  }
  async deleteChannel(id: string) {
    await this.req<void>('DELETE', `/v1/notifications/channels/${encodeURIComponent(id)}`);
  }
  testChannel(id: string) {
    return this.req<W.ChannelTestResult>('POST', `/v1/notifications/channels/${encodeURIComponent(id)}/test`, {});
  }
  monitoring() {
    return this.req<W.MonitoringSummary>('GET', '/v1/monitoring/summary');
  }
  async alerts(state = 'open', signal?: AbortSignal) {
    const path = `/v1/alerts?state=${encodeURIComponent(state)}`;
    if (!signal) return this.req<W.AlertInfo[]>('GET', path, undefined, 'array');

    // Private previews must withdraw an old report if their own read goes unanswered.
    const deadline = new AbortController();
    const lifetime = AbortSignal.any([signal, deadline.signal]);
    let timer: number | undefined;
    const silence = new Promise<never>((_, reject) => {
      timer = window.setTimeout(() => {
        reject(new ApiError(0, 'network', 'The alerts request did not answer'));
        deadline.abort();
      }, 10_000);
    });
    try {
      return await Promise.race([
        this.req<W.AlertInfo[]>('GET', path, undefined, 'array', undefined, undefined, lifetime),
        silence,
      ]);
    } finally {
      window.clearTimeout(timer);
    }
  }
  ackAlert(id: string) {
    return this.req<W.AlertInfo>('POST', `/v1/alerts/${encodeURIComponent(id)}/ack`, {});
  }
  resolveAlert(id: string) {
    return this.req<W.AlertInfo>('POST', `/v1/alerts/${encodeURIComponent(id)}/resolve`, {});
  }
  askToFix(id: string, reason?: string) {
    // approve is always false: the request waits in Approvals for a human.
    return this.req<Action>('POST', `/v1/alerts/${encodeURIComponent(id)}/fix`, { approve: false, reason: reason ?? null });
  }
  auditEvents(o: { limit?: number; after_seq?: number } = {}) {
    const q = new URLSearchParams({ limit: String(o.limit ?? 200) });
    if (o.after_seq) q.set('after_seq', String(o.after_seq));
    return this.req<W.AuditRecord[]>('GET', `/v1/audit/events?${q}`, undefined, 'array');
  }
  auditVerify() {
    return this.req<W.AuditVerifyResult>('GET', '/v1/audit/verify');
  }
}

/** A browser session the window may load: for this app, on an http(s) URL whose first label is `<app>--<key>`. */
export function checkBrowser(s: BrowserSession, appId: string): BrowserSession {
  let url: URL | undefined;
  try { url = new URL(s.url); } catch { url = undefined; }
  if (s.app_id !== appId || !/^[0-9a-f]{16}$/.test(s.person_key) || (s.password != null && typeof s.password !== 'string') || !url || !['http:', 'https:'].includes(url.protocol) || url.hostname.split('.')[0] !== `${appId}--${s.person_key}`) throw new ApiError(200, 'unknown', 'Invalid gateway browser session');
  return s;
}
