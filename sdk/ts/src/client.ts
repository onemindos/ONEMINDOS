// SPDX-License-Identifier: Apache-2.0
// The hand-written transport over the generated types (SDK.md §3): auth, retries with one
// idempotency key per logical call, approve read-back, typed errors, the hub clock offset.

import type { components, paths } from "./gen/schema.js";
import { AmbiguousResultError, errorFor, NetworkError, OneMindError, UnexpectedResponseError } from "./errors.js";
import { type BoxCodeAsker, completeStepUp, type PasskeySigner, STEP_UP_HEADER, stepUpOf, type StepUpVerification } from "./stepup.js";
import { EventsApi } from "./events.js";
import { caFetch } from "./nodeca.js";
import { PROTOCOL_HEADER, PROTOCOL_VERSION } from "./protocol.js";

export type Instance = components["schemas"]["Instance"];
export type StatusView = components["schemas"]["StatusView"];
export type Node = components["schemas"]["Node"];
export type CatalogApp = components["schemas"]["CatalogApp"];
export type Action = components["schemas"]["Action"];
export type AgentBrowserSite = components["schemas"]["AgentBrowserSite"];
export type AgentBrowserStatus = components["schemas"]["AgentBrowserStatus"];
export type AgentBrowserSession = components["schemas"]["AgentBrowserSession"];
export type AgentBrowserSiteBody = components["schemas"]["SiteBody"];
export type AgentBrowserSiteRemoved = components["schemas"]["SiteRemoved"];
export type AuditRecord = components["schemas"]["AuditRecord"];
export type AuditVerify = components["schemas"]["AuditVerify"];
export type LegacyTurnEvent = paths["/v1/legacy/turns"]["post"]["responses"][200]["content"]["application/x-ndjson"];
/** The caller's OneMind rail: at most five moments, filtered by the mode (`GET /v1/me/moments`). */
export type MomentList = components["schemas"]["MomentList"];
/** One moment: a short card an app offers about one real record, request or machine; it always expires. */
export type Moment = components["schemas"]["Moment"];
/** The caller's push budget (at most three a day) and the apps and kinds they muted. */
export type MomentSettingsView = components["schemas"]["MomentSettingsView"];
export type MomentMode = NonNullable<MomentList["mode"]>;
export type LegacyBriefing = paths["/v1/legacy/briefing"]["get"]["responses"][200]["content"]["application/json"];
/** One section of the brief: its state, source and the lines (each with an in-app link and an age). */
export type BriefSection = components["schemas"]["BriefSection"];
/** This box's interfaces, gateway, DNS and listening ports, read only (`/v1/network`, owner only). */
export type NetworkView = components["schemas"]["NetworkView"];
/** What to change on a wired interface (`PUT /v1/network/{iface}`, P-08): a fixed IPv4 setup or back to DHCP. */
export type NetworkConfigBody = components["schemas"]["NetworkConfigBody"];
/** The approval and reachability check for a pending wired network change. */
export type NetworkConfirmBody = components["schemas"]["NetworkConfirmBody"];
/** The answer of `POST /v1/network/{iface}/confirm`. */
export type NetworkConfirm = components["schemas"]["NetworkConfirm"];
/** People's phones and laptops on the mesh and the one-time keys waiting for the caller (`GET /v1/mesh/devices`). */
export type MeshDeviceList = components["schemas"]["MeshDeviceList"];
/** One person's device on the mesh (a user-owned, untagged Headscale node). */
export type MeshDevice = components["schemas"]["MeshDevice"];
/** Ask to add a device (`POST /v1/mesh/devices`): it files `mesh.device.add`, which an owner approves. */
export type MeshDeviceAddBody = components["schemas"]["MeshDeviceAddBody"];
/** The approved one-time key, answered once to the person who asked (`POST /v1/mesh/devices/key`). */
export type MeshDeviceKey = components["schemas"]["MeshDeviceKey"];
/** The box's own screen as the full-screen dashboard (`/v1/instance/kiosk`, owner only). */
export type KioskState = components["schemas"]["KioskState"];
/** The box's own screen settings and the monitors connected now (`GET /v1/system/display`, owner only, I17). */
export type DisplayView = components["schemas"]["DisplayView"];
/** What the box's own screen plays through now, or why that is not known (`GET /v1/system/sound`, owner only, WO-91). */
export type SoundOutput = components["schemas"]["SoundOutput"];
/** The whole screen setting a PUT replaces: blank time, brightness and each remembered monitor's mode and rotation. */
export type DisplayChange = components["schemas"]["DisplayChange"];

/** One name an owner asked for under their own domain (`<app>.<domain>`); `approved` is a recorded decision only. */
export interface DomainHost {
  hostname: string;
  app_id: string;
  state: "requested" | "approved" | string;
  requested_by: string | null;
  approved_by: string | null;
  updated_at: string | null;
  public: boolean;
}
/** A registered domain, its proof record (a TXT record to add at the DNS provider) and its names. */
export interface DomainView {
  domain: string;
  verified: boolean;
  verified_at: string | null;
  proof: { type: "TXT"; name: string; value: string };
  hosts: DomainHost[];
}
/** `GET /v1/domains`: `enabled` is false until the owner turns bring-your-own-domain on for the box. */
export interface DomainsSummary {
  enabled: boolean;
  acme: { account_thumbprint: string | null; issuance: string };
  domains: DomainView[];
}

/** "Check my connection" (I26): the hops and loss from one mtr run on the box (`POST /v1/network/check`, owner only). */
export type MtrReport = components["schemas"]["MtrReport"];

/** The box's live firewall, explained in plain words, read only (`/v1/network/firewall`, owner only). */
export type FirewallView = components["schemas"]["FirewallView"];
/** One port the owner opened (P-09 part 2): pending until confirmed, then kept; a pending rule reverts at `expires_at`. */
export type AllowRule = components["schemas"]["AllowRule"];
/** What to ask for: one port, one protocol, the home network (`lan`) or the mesh. The internet is not an option. */
export type AllowRequest = components["schemas"]["AllowRequest"];
/** The caller's own Home document (UMB-P07, `/v1/me/home`). */
export type HomeView = components["schemas"]["HomeView"];
export type HomeBody = components["schemas"]["HomeBody"];
/** How the box looks for this person (`/v1/appearance`): mode, accent colours, wallpaper, brand. */
export type AppearanceView = components["schemas"]["AppearanceView"];
/** A Home document with the validator to send back on the next save. */
export interface HomeWithEtag {
  home: HomeView;
  etag: string;
}

/** A person's own Spaces document and the validator needed to save it. */
export type SpacesDocument = components["schemas"]["SpacesDocument"];
export type Space = components["schemas"]["Space"];
export type SpaceSlot = components["schemas"]["SpaceSlot"];
export type StarterKit = components["schemas"]["StarterKit"];
export interface SpacesWithEtag {
  spaces: SpacesDocument;
  etag: string;
}

/** A person's notification routing document (GET /v1/notifications/preferences) with the ETag to send back. */
export interface NotificationPreferencesWithEtag {
  prefs: Record<string, unknown>;
  etag: string;
}

export const SDK_VERSION = "0.1.0";
export const TERMINAL_STATES = new Set(["succeeded", "failed", "cancelled", "expired", "outcome_unknown"]);

/** Supplies the bearer token; onUnauthenticated() may refresh it once after a 401. */
export interface TokenProvider {
  token(): Promise<string> | string;
  onUnauthenticated?(): Promise<boolean>;
}

export function staticToken(token: string): TokenProvider {
  return { token: () => token };
}

export interface ClientOptions {
  baseUrl: string;
  token?: string | TokenProvider;
  /** A browser sign-in has no token here: its cookie goes along by itself. This value, the same in every tab of that
   *  one sign-in and different for the next, lets those tabs share one live feed. It is only hashed, never sent. */
  feedKey?: string;
  /** Per-attempt timeout in ms (default 10 000). */
  timeoutMs?: number;
  /** Attempts for retryable calls (default 3). */
  retries?: number;
  /** The caller's principal id: lets a lost approve be confirmed by reading the action back. */
  principal?: string;
  fetch?: typeof fetch;
  /** Receives one-time warnings (plain http to a non-local hub). Default: console.warn. */
  onWarning?: (message: string) => void;
  /** Called after each attempt with method, path (no query), status (0 = network) and duration. */
  onTrace?: (method: string, path: string, status: number, ms: number) => void;
  sleep?: (ms: number) => Promise<void>;
  /** The person's authenticator (browser WebAuthn, the phone's passkeys). When set, a change the hub
   *  answers with a named step-up (401 step_up_required + details.step_up) is confirmed in place and
   *  sent once more with the grant (stepup.ts). Unset: the 401 reaches the caller as before. */
  stepUp?: PasskeySigner;
  /** Selects passkey or password and authenticator when the gateway asks to confirm a change. */
  stepUpVerification?: StepUpVerification;
  /** Asks the person for the code the box's own screen shows (N-1 b: an L2 change before the first proven
   *  key). Unset: such a change fails with reason box_code_required instead of showing a code nobody types. */
  boxCode?: BoxCodeAsker;
}

/** Filters of GET /v1/actions; the hub applies them. Omitted values are left out. */
export interface ActionsQuery {
  state?: Action["state"];
  limit?: number;
  cursor?: string;
}

export interface RequestActionInput {
  type: "app.install" | "app.remove" | (string & {});
  appId: string;
  /** Default 24 h, counted on the hub's clock. */
  expiresInMs?: number;
  /** An absolute RFC 3339 expiry; wins over expiresInMs. A caller replaying one logical request by
   * hand passes the same value, because the hub compares it (to the second) with the first call. */
  expiresAt?: string;
  /** Default: a fresh UUIDv4, reused on every retry of this one call. */
  idempotencyKey?: string;
}

export interface AuditQuery {
  afterSeq?: number;
  beforeSeq?: number;
  event?: string;
  principalId?: string;
  actionId?: string;
  since?: string;
  until?: string;
  limit?: number;
}

interface Req {
  method: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  path: string;
  body?: unknown;
  retry?: boolean;
  redirect?: RequestRedirect;
  /** Override the default timeout for one deliberately long local operation. */
  timeoutMs?: number;
  /** Optional caller-owned lifetime, including body reads and any identity continuation. */
  signal?: AbortSignal;
  headers?: Record<string, string>;
}

const RETRY_STATUSES = new Set([429, 502, 503, 504]);

export class OneMind {
  readonly baseUrl: string;
  readonly events: EventsApi;
  /** @internal */ readonly fetchImpl: typeof fetch;
  /** @internal */ readonly tokens: TokenProvider;
  /** @internal */ readonly sleep: (ms: number) => Promise<void>;
  private readonly timeoutMs: number;
  private readonly attempts: number;
  private readonly principal?: string;
  private readonly onWarning: (m: string) => void;
  private readonly onTrace?: ClientOptions["onTrace"];
  private readonly signer?: PasskeySigner;
  private readonly verification?: StepUpVerification;
  private readonly boxCode?: BoxCodeAsker;
  private warned = false;
  private offsetMs = 0;
  /** expires_at fixed per idempotency key: the hub compares the whole body on a replay, so a retry
   *  that recomputed it in a later second would get a 409. Bounded; expired entries are dropped. */
  private readonly expiries = new Map<string, { text: string; at: number }>();

  constructor(opts: ClientOptions) {
    const url = normalizeHubUrl(opts.baseUrl);
    this.baseUrl = url;
    this.tokens = typeof opts.token === "string" || opts.token === undefined ? staticToken(opts.token ?? "") : opts.token;
    this.timeoutMs = opts.timeoutMs ?? 10_000;
    this.attempts = Math.max(1, opts.retries ?? 3);
    this.principal = opts.principal;
    this.fetchImpl = opts.fetch ?? globalThis.fetch.bind(globalThis);
    this.onWarning = opts.onWarning ?? ((m) => console.warn(`onemind: warning: ${m}`));
    this.onTrace = opts.onTrace;
    this.signer = opts.stepUp;
    this.verification = opts.stepUpVerification;
    this.boxCode = opts.boxCode;
    this.sleep = opts.sleep ?? ((ms) => new Promise((r) => setTimeout(r, ms)));
    this.events = new EventsApi(this, typeof opts.token === "string" && opts.token ? `Bearer ${opts.token}` : opts.feedKey ? `browser ${opts.feedKey}` : undefined);
  }

  /** ONEMIND_HUB + ONEMIND_TOKEN, else ONEMIND_GATEWAY_URL + ONEMIND_AGENT_TOKEN (contract §11.2).
   *  With ONEMIND_GATEWAY_CA (PEM text) set, the client verifies TLS against that CA only (Node). */
  static fromEnv(env: Record<string, string | undefined> = (globalThis as { process?: { env?: Record<string, string | undefined> } }).process?.env ?? {}, extra: Partial<ClientOptions> = {}) {
    const hub = env.ONEMIND_HUB || env.ONEMIND_GATEWAY_URL;
    if (!hub) throw new Error("onemind: set ONEMIND_HUB (and ONEMIND_TOKEN) or ONEMIND_GATEWAY_URL");
    const token = env.ONEMIND_HUB ? env.ONEMIND_TOKEN : env.ONEMIND_AGENT_TOKEN;
    // ONEMIND_GATEWAY_CA (PEM): trust the box CA for this client, Node only; `extra.fetch` still wins.
    const ca = env.ONEMIND_GATEWAY_CA?.trim();
    return new OneMind({ ...(ca ? { fetch: caFetch(ca) } : {}), ...extra, baseUrl: hub, token: token ?? "" });
  }

  toString(): string {
    return `OneMind(hub=${this.baseUrl}, principal=${this.principal ?? "?"})`;
  }

  /** The hub's clock as last seen in a Date header. */
  hubNow(): number {
    return Date.now() + this.offsetMs;
  }

  private expiryFor(key: string | undefined, spanMs: number): string {
    const now = this.hubNow();
    const fmt = (ms: number) => new Date(ms).toISOString().replace(/\.\d{3}Z$/, "Z");
    if (key === undefined) return fmt(now + spanMs);
    const hit = this.expiries.get(key);
    if (hit && hit.at > now) return hit.text;
    const text = fmt(now + spanMs);
    this.expiries.delete(key);
    this.expiries.set(key, { text, at: now + spanMs });
    for (const [k, v] of this.expiries) if (v.at <= now) this.expiries.delete(k);
    while (this.expiries.size > 1024) this.expiries.delete(this.expiries.keys().next().value as string);
    return text;
  }

  hubOffsetMs(): number {
    return this.offsetMs;
  }

  // ---- operations ------------------------------------------------------------------------------
  async healthz(): Promise<boolean> {
    return ((await this.call<{ ok: boolean }>({ method: "GET", path: "/healthz" })) ?? { ok: false }).ok;
  }

  readonly instance = {
    get: () => this.call<Instance>({ method: "GET", path: "/v1/instance" }),
    /** The box's own screen as the full-screen dashboard. Owner only; the screen switches within seconds. */
    kiosk: {
      get: () => this.call<KioskState>({ method: "GET", path: "/v1/instance/kiosk" }),
      set: (enabled: boolean) => this.call<KioskState>({ method: "PUT", path: "/v1/instance/kiosk", body: { enabled } }),
    },
  };

  /** The box's own screen: when it blanks, brightness, each monitor's mode and rotation. Owner only; applied within seconds. */
  readonly display = {
    get: () => this.call<DisplayView>({ method: "GET", path: "/v1/system/display" }),
    set: (change: DisplayChange) => this.call<DisplayView>({ method: "PUT", path: "/v1/system/display", body: change }),
  };

  /** The output the box's own screen plays through: its kind, level and whether it is off. Owner only; it changes nothing. */
  readonly sound = {
    get: (node?: string) => this.call<SoundOutput>({ method: "GET", path: `/v1/system/sound${node ? `?node=${encodeURIComponent(node)}` : ""}` }),
  };

  /** Bring your own domain (NET-DOM-01, owner only). A domain is proved with a TXT record. Public host status reports HTTPS configuration on the hub. */
  readonly domains = {
    list: () => this.call<DomainsSummary>({ method: "GET", path: "/v1/domains" }),
    add: (domain: string) => this.call<DomainView>({ method: "POST", path: "/v1/domains", body: { domain } }),
    check: (domain: string) =>
      this.call<{ domain: DomainView; proof_found: boolean }>({ method: "POST", path: `/v1/domains/${encodeURIComponent(domain)}/check` }),
    remove: (domain: string) => this.call<void>({ method: "DELETE", path: `/v1/domains/${encodeURIComponent(domain)}` }),
    /** Ask for `<app>.<domain>`. It stays "requested" until the owner approves the name, typed in full. */
    requestHost: (domain: string, appId: string) =>
      this.call<DomainHost>({ method: "POST", path: `/v1/domains/${encodeURIComponent(domain)}/hosts`, body: { app_id: appId } }),
    /** Approve one name: `confirm` must be the hostname typed in full. Records a decision only; nothing is served yet. */
    approveHost: (hostname: string, confirm: string) =>
      this.call<DomainHost>({ method: "POST", path: `/v1/domains/hosts/${encodeURIComponent(hostname)}/approve`, body: { confirm } }),
    /** Withdraw a requested or approved name. */
    removeHost: (hostname: string) => this.call<void>({ method: "DELETE", path: `/v1/domains/hosts/${encodeURIComponent(hostname)}` }),
  };

  /** status.get (FD-01): what needs attention, per source. A source that cannot be read is "unknown", never "ok". */
  readonly status = { get: () => this.call<StatusView>({ method: "GET", path: "/v1/status" }) };

  private async fileMapAction(type: string, params: Record<string, unknown>, idempotencyKey?: string): Promise<Action> {
    await this.instance.get(); // learn the hub clock first
    const key = idempotencyKey ?? uuid4();
    return this.call<Action>({ method: "POST", path: "/v1/actions", retry: true,
      body: { type, params, idempotency_key: key, expires_at: this.expiryFor(key, 24 * 3600_000) } });
  }

  /** Offline maps: the installed basemap packs and the map sites. Removing a pack only FILES a request; the owner approves it. */
  readonly maps = {
    packs: () => this.call<components["schemas"]["Packs"]>({ method: "GET", path: "/v1/map/packs" }),
    sites: () => this.call<components["schemas"]["GeoSite"][]>({ method: "GET", path: "/v1/sites" }),
    /** The signed catalogue of regions this box can add, or `state: "not_configured"` on a box with none. */
    regions: () => this.call<components["schemas"]["Regions"]>({ method: "GET", path: "/v1/map/regions" }),
    /** Map files the owner copied into the .incoming folder of the packs volume, each checked (owner only). */
    imports: () => this.call<components["schemas"]["Imports"]>({ method: "GET", path: "/v1/map/imports" }),
    requestPackRemoval: (packId: string, idempotencyKey?: string): Promise<Action> =>
      this.fileMapAction("map.pack.remove", { pack_id: packId }, idempotencyKey),
    /** Files map.pack.add with the size and digest the owner was shown, so a changed catalogue is refused. */
    requestPackAdd: (region: { id: string; bytes: number; sha256: string }, idempotencyKey?: string): Promise<Action> =>
      this.fileMapAction("map.pack.add", { region_id: region.id, expected_bytes: region.bytes, expected_sha256: region.sha256 }, idempotencyKey),
    /** Files map.pack.import for a file in .incoming; the owner approves it, then the box checks and records it. */
    requestPackImport: (file: { file: string; id?: string; region?: string }, idempotencyKey?: string): Promise<Action> =>
      this.fileMapAction("map.pack.import", file, idempotencyKey),
    /** Files map.catalogue.set. Omit both fields to refresh the catalogue already set. Owner only. */
    requestCatalogue: (input: { url?: string; publicKey?: string } = {}, idempotencyKey?: string): Promise<Action> =>
      this.fileMapAction("map.catalogue.set",
        { ...(input.url === undefined ? {} : { url: input.url }), ...(input.publicKey === undefined ? {} : { public_key: input.publicKey }) }, idempotencyKey),
  };

  /** Devices that joined through an integration (J3). Asking a device to act only FILES a physical action; a person approves it. */
  readonly integrationDevices = {
    list: () => this.call<components["schemas"]["IntegrationDevice"][]>({ method: "GET", path: "/v1/integration-devices" }),
    requestCommand: async (deviceId: string, command: string, args: Record<string, string | number | boolean> = {}, idempotencyKey?: string): Promise<Action> => {
      await this.instance.get(); // learn the hub clock first
      const key = idempotencyKey ?? uuid4();
      return this.call<Action>({ method: "POST", path: "/v1/actions", retry: true,
        body: { type: "device.command", params: { device_id: deviceId, command, args }, idempotency_key: key, expires_at: this.expiryFor(key, 600_000) } });
    },
  };

  /** The event subject tree: who may publish where, and how long each stream keeps messages. Read only. */
  readonly subjects = {
    tree: () => this.call<components["schemas"]["SubjectTree"]>({ method: "GET", path: "/v1/subjects" }),
    check: (subject: string, publisher: "gateway" | "node" | "app" | "agent", ownerId?: string) =>
      this.call<components["schemas"]["SubjectTreeCheck"]>({ method: "GET",
        path: `/v1/subjects/check?${new URLSearchParams({ subject, publisher, ...(ownerId ? { owner_id: ownerId } : {}) })}` }),
  };

  readonly nodes = {
    list: () => this.call<Node[]>({ method: "GET", path: "/v1/nodes" }),
    get: (id: string) => this.call<Node>({ method: "GET", path: `/v1/nodes/${encodeURIComponent(id)}` }),
  };

  readonly network = {
    wifi: (scan = false) => this.call<components["schemas"]["WiFiView"]>({
      method: "GET", path: scan ? "/v1/network/wifi?scan=true" : "/v1/network/wifi",
    }),
    joinWifi: (body: components["schemas"]["WiFiJoin"]) =>
      this.call<Action>({ method: "POST", path: "/v1/network/wifi/join", body, redirect: "error" }),
    keepWifi: (actionId: string) => this.call<components["schemas"]["WiFiChange"]>({
      method: "POST", path: "/v1/network/wifi/keep", body: { action_id: actionId, verified_reachable: true },
    }),

    view: () => this.call<NetworkView>({ method: "GET", path: "/v1/network" }),
    /** network.check (I26): ten probes from the box to `target` (default 1.1.1.1); `ok` false carries a plain `message`. */
    check: (target?: string) => this.call<MtrReport>({ method: "POST", path: "/v1/network/check", body: target ? { target } : {} }),
    /** network.firewall (P-09 part 1): what the box's firewall lets in, and from where. Read only. */
    firewall: () => this.call<FirewallView>({ method: "GET", path: "/v1/network/firewall" }),
    /** network.firewall.allow (P-09 part 2): files a `firewall.allow` action; an owner approves it with a passkey,
     * then the rule is pending until `confirmAllow`. Safe to retry (one idempotency key). */
    allow: (input: AllowRequest) => this.call<Action>({ method: "POST", path: "/v1/network/firewall/allow", body: input, retry: true }),
    /** network.firewall.allow.confirm: keep a pending rule (owner only). A rule that reverted already is a 404. */
    confirmAllow: (id: string) => this.call<{ id: string; state: string }>({ method: "POST", path: `/v1/network/firewall/allow/${encodeURIComponent(id)}/confirm` }),
    /** network.firewall.allow.remove: take a rule away, pending or confirmed (owner only). */
    removeAllow: (id: string) => this.call<{ id: string; removed: boolean }>({ method: "DELETE", path: `/v1/network/firewall/allow/${encodeURIComponent(id)}` }),
    /** Ask for a fixed address or DHCP on a cable interface. Files an action an owner approves with a passkey; nothing changes before. */
    configure: (iface: string, body: NetworkConfigBody) =>
      this.call<Action>({ method: "PUT", path: `/v1/network/${encodeURIComponent(iface)}`, body, retry: true }),
    /** Keep the identified change after verifying the dashboard loads at the interface's new IPv4 address. */
    confirm: (iface: string, body: NetworkConfirmBody) =>
      this.call<NetworkConfirm>({ method: "POST", path: `/v1/network/${encodeURIComponent(iface)}/confirm`, body }),
  };

  /** People's phones and laptops on the mesh (NETWORKING.md §5.5). Adding one is an action an owner approves;
   * the key it mints is collected once by the person who asked and never stored by the box. */
  readonly mesh = {
    devices: () => this.call<MeshDeviceList>({ method: "GET", path: "/v1/mesh/devices" }),
    /** mesh.device_add: files `mesh.device.add`. Safe to retry (one idempotency key). */
    addDevice: (body: Omit<MeshDeviceAddBody, "idempotency_key">, idempotencyKey: string = uuid4()) =>
      this.call<Action>({ method: "POST", path: "/v1/mesh/devices", body, retry: true, headers: { "Idempotency-Key": idempotencyKey } }),
    /** mesh.device_key_collect: the key, once. Never retried: the box keeps no copy, so a repeat with the same
     * key answers 409 mesh_key_collected and any other repeat 404 mesh_key_gone. */
    collectKey: (actionId: string, idempotencyKey: string = uuid4()) =>
      this.call<MeshDeviceKey>({ method: "POST", path: "/v1/mesh/devices/key", body: { action_id: actionId },
        headers: { "Idempotency-Key": idempotencyKey } }),
    /** mesh.device_key_revoke: expire an approved key nobody used yet. Safe to retry (one idempotency key). */
    revokeKey: (actionId: string, idempotencyKey: string = uuid4()) =>
      this.call<void>({ method: "DELETE", path: `/v1/mesh/devices/key/${encodeURIComponent(actionId)}`, retry: true,
        headers: { "Idempotency-Key": idempotencyKey } }),
    /** mesh.device_remove: take a device off the mesh at once (owner, or the device's own person). Safe to retry. */
    removeDevice: (deviceId: string, idempotencyKey: string = uuid4()) =>
      this.call<void>({ method: "DELETE", path: `/v1/mesh/devices/${encodeURIComponent(deviceId)}`, retry: true,
        headers: { "Idempotency-Key": idempotencyKey } }),
  };

  // Tips are served by the hub. Do not follow a redirect out to a content host.
  readonly tips = {
    list: () => this.call<components["schemas"]["TipList"]>({
      method: "GET", path: "/v1/tips", redirect: "error",
    }),
    collections: () => this.call<components["schemas"]["TipCollections"]>({
      method: "GET", path: "/v1/tips/collections", redirect: "error",
    }),
    /** What changed in the running OneMind version, from the Tips pack that ships in the image. */
    whatsNew: () => this.call<components["schemas"]["TipWhatsNew"]>({
      method: "GET", path: "/v1/tips/whats-new", redirect: "error",
    }),
    get: (id: string) => this.call<components["schemas"]["TipView"]>({
      method: "GET", path: `/v1/tips/${encodeURIComponent(id)}`, redirect: "error",
    }),
  };

  readonly apps = {
    list: () => this.call<CatalogApp[]>({ method: "GET", path: "/v1/apps" }),
  };

  /**
   * The agent browser (#694): the sites an AI agent may visit and its browsing sessions. The owner reads everything and can
   * take a site away or end a session at once. Adding a site only FILES a request (`agentbrowser.site.allow`) that the owner
   * approves in the approval queue; nothing here approves it.
   */
  readonly agentBrowser = {
    /** Whether this box can run the agent browser at all, and why not (GET /v1/agent-browser). */
    status: () => this.call<AgentBrowserStatus>({ method: "GET", path: "/v1/agent-browser" }),
    sites: () => this.call<AgentBrowserSite[]>({ method: "GET", path: "/v1/agent-browser/sites" }),
    /**
     * Files the request. Always keyed (a fresh key when none is given), so the SDK's own retry after a lost reply replays
     * the first request instead of filing a second one; pass the same key again to make a manual retry safe too.
     */
    requestSite: (body: AgentBrowserSiteBody, idempotencyKey: string = uuid4()) =>
      this.call<Action>({ method: "POST", path: "/v1/agent-browser/sites", body, retry: true, headers: { "Idempotency-Key": idempotencyKey } }),
    removeSite: (id: string) =>
      this.call<AgentBrowserSiteRemoved>({ method: "DELETE", path: `/v1/agent-browser/sites/${encodeURIComponent(id)}` }),
    sessions: () => this.call<AgentBrowserSession[]>({ method: "GET", path: "/v1/agent-browser/sessions" }),
    endSession: (id: string) =>
      this.call<AgentBrowserSession>({ method: "DELETE", path: `/v1/agent-browser/sessions/${encodeURIComponent(id)}` }),
  };

  readonly legacy = {
    /** Streams events from one chat turn, with a caller-supplied key for replaying the same turn. */
    turn: (body: components["schemas"]["Turn"], key: string, signal?: AbortSignal): AsyncIterable<LegacyTurnEvent> =>
      this.legacyTurn(body, key, signal),
    /**
     * The brief made by rules from the box's own views (sections with sources, ages and links).
     * `words: "legacy"` also asks the on-box model to word the same facts; without a model it stays plain.
     */
    /**
     * Reads a text aloud with the box's own voice (espeak-ng) and returns the WAV audio. The box makes it for this
     * call and never stores it. A box with no voice engine answers 503 `unavailable`.
     */
    speak: (text: string, signal?: AbortSignal): Promise<Blob> => this.legacySpeak(text, signal),
    briefing: (timezone?: string, opts: { words?: "rules" | "legacy" } = {}) => {
      const params = new URLSearchParams();
      if (timezone !== undefined) params.set("timezone", timezone);
      if (opts.words !== undefined) params.set("words", opts.words);
      const query = params.toString();
      return this.call<LegacyBriefing>({ method: "GET", path: `/v1/legacy/briefing${query ? `?${query}` : ""}` });
    },
  };

  readonly actions = {
    /** actions.create: files the action in awaiting_approval; safe to retry (one idempotency key). */
    request: async (input: RequestActionInput): Promise<Action> => {
      await this.instance.get(); // learn the hub clock first
      const body = {
        type: input.type,
        params: { app_id: input.appId },
        idempotency_key: input.idempotencyKey ?? uuid4(),
        expires_at: input.expiresAt ?? this.expiryFor(input.idempotencyKey, input.expiresInMs ?? 24 * 3600_000),
      };
      return this.call<Action>({ method: "POST", path: "/v1/actions", body, retry: true });
    },
    /** actions.list: ONE page, the newest 100 (the hub pages this list). It is not every action: use listAll, or
     * ask for `state: "awaiting_approval"` when you only need what waits. */
    list: (q: ActionsQuery = {}) => this.actions.listPage(q).then((p) => p.actions),
    /** One page and the cursor of the next (undefined at the end), newest first. */
    listPage: async (q: ActionsQuery = {}): Promise<{ actions: Action[]; next?: string }> => {
      const qs = new URLSearchParams();
      if (q.state) qs.set("state", q.state);
      if (q.limit) qs.set("limit", String(q.limit));
      if (q.cursor) qs.set("cursor", q.cursor);
      const r = await this.callWithHeaders<Action[]>({ method: "GET", path: `/v1/actions${qs.size ? `?${qs}` : ""}` });
      const m = /<([^>]+)>\s*;\s*rel="?next"?/.exec(r.headers.get("Link") ?? "");
      const next = m?.[1] ? new URL(m[1], "http://hub.invalid").searchParams.get("cursor") ?? undefined : undefined;
      return { actions: r.body ?? [], next };
    },
    /** Every action matching `q` (follows the Link cursors), newest first; stops at `max` when given. */
    listAll: async (q: ActionsQuery = {}, max?: number): Promise<Action[]> => {
      const all: Action[] = [];
      let cursor = q.cursor;
      for (;;) {
        const page = await this.actions.listPage({ ...q, cursor });
        all.push(...page.actions);
        if (max !== undefined && all.length >= max) return all.slice(0, max);
        if (!page.next) return all;
        cursor = page.next;
      }
    },
    get: (id: string) => this.call<Action>({ method: "GET", path: `/v1/actions/${encodeURIComponent(id)}` }),
    /** planSha256: the plan the approver was shown (Action.plan_sha256); an action with a plan is refused without it (409 plan_unchecked). */
    approve: (id: string, planSha256?: string | null) => this.decide(id, "approve", planSha256),
    deny: (id: string) => this.decide(id, "deny"),
    /** Poll until the action is terminal (or the signal aborts). */
    wait: async (id: string, opts: { everyMs?: number; signal?: AbortSignal; onChange?: (a: Action) => void } = {}) => {
      let last = "";
      for (;;) {
        const a = await this.actions.get(id);
        if (a.state !== last) {
          last = a.state;
          opts.onChange?.(a);
        }
        if (TERMINAL_STATES.has(a.state) || opts.signal?.aborted) return a;
        await this.sleep(opts.everyMs ?? 2000);
      }
    },
  };

  readonly starterKit = {
    /** The optional starter kit: real Market apps and Space layouts. Reading it installs nothing. */
    get: () => this.call<StarterKit>({ method: "GET", path: "/v1/starter-kit", retry: true }),
  };

  readonly me = {
    moments: {
      /** The rail: at most five, attention first; `mode` previews another mode instead of the box's. */
      list: (mode?: MomentMode) =>
        this.call<MomentList>({ method: "GET", path: `/v1/me/moments${mode ? `?mode=${encodeURIComponent(mode)}` : ""}`, retry: true }),
      /** Hide one card ("this"), Fewer like this ("kind") or Not from this app ("app"), for the caller only. */
      dismiss: (id: string, scope: "this" | "kind" | "app" = "this") =>
        this.call<MomentSettingsView>({ method: "POST", path: `/v1/me/moments/${encodeURIComponent(id)}/dismiss`, body: { scope } }),
      settings: {
        get: () => this.call<MomentSettingsView>({ method: "GET", path: "/v1/me/moments/settings", retry: true }),
        /** Replace the caller's choices; the push budget can be lowered, never raised above three. */
        save: (body: { push_limit: number; muted: string[] }) =>
          this.call<MomentSettingsView>({ method: "PUT", path: "/v1/me/moments/settings", body }),
      },
    },
    spaces: {
      get: async (): Promise<SpacesWithEtag> => {
        const { body, headers } = await this.raw<SpacesDocument>({ method: "GET", path: "/v1/me/spaces", retry: true });
        return { spaces: body, etag: headers.get("etag") ?? "" };
      },
      save: async (doc: SpacesDocument, etag: string): Promise<SpacesWithEtag> => {
        const { body, headers } = await this.raw<SpacesDocument>({ method: "PUT", path: "/v1/me/spaces", body: doc, headers: { "If-Match": etag } });
        return { spaces: body, etag: headers.get("etag") ?? "" };
      },
    },
    home: {
      /** The caller's resolved Home and its ETag. */
      get: async (): Promise<HomeWithEtag> => {
        const { body, headers } = await this.raw<HomeView>({ method: "GET", path: "/v1/me/home", retry: true });
        return { home: body, etag: headers.get("etag") ?? "" };
      },
      /** Replace the whole document; `etag` is the one read last (a stale one answers 412). */
      save: async (doc: HomeBody, etag: string): Promise<HomeWithEtag> => {
        const { body, headers } = await this.raw<HomeView>({ method: "PUT", path: "/v1/me/home", body: doc, headers: { "If-Match": etag } });
        return { home: body, etag: headers.get("etag") ?? "" };
      },
    },
    appearance: {
      /** How the box looks for this person, and its ETag (it changes when their Home appearance does). */
      get: async (): Promise<{ appearance: AppearanceView; etag: string }> => {
        const { body, headers } = await this.raw<AppearanceView>({ method: "GET", path: "/v1/appearance", retry: true });
        return { appearance: body, etag: headers.get("etag") ?? "" };
      },
    },
  };

  readonly notifications = {
    devices: () => this.call<components['schemas']['PushRegistration'][]>({ method: 'GET', path: '/v1/push/registrations', retry: true }),
    createChannel: (body: components['schemas']['ChannelIn']) =>
      this.call<unknown>({ method: 'POST', path: '/v1/notifications/channels', body }),
    preferences: {
      /** The caller's routing document (quiet hours, routes, digest) and its ETag. */
      get: async (): Promise<NotificationPreferencesWithEtag> => {
        const { body, headers } = await this.raw<Record<string, unknown>>({ method: "GET", path: "/v1/notifications/preferences", retry: true });
        return { prefs: body, etag: headers.get("etag") ?? "" };
      },
      /** Replace the whole document; a stale `etag` answers 409 (never retried). */
      save: async (doc: Record<string, unknown>, etag: string): Promise<NotificationPreferencesWithEtag> => {
        const { body, headers } = await this.raw<Record<string, unknown>>({ method: "PUT", path: "/v1/notifications/preferences", body: doc, headers: { "If-Match": etag } });
        return { prefs: body, etag: headers.get("etag") ?? "" };
      },
    },
  };

  readonly audit = {
    /** audit.events.list; `more` is true when the gateway sent Link rel="next". */
    list: async (q: AuditQuery = {}): Promise<{ records: AuditRecord[]; more: boolean }> => {
      const p = new URLSearchParams();
      const map: Record<string, unknown> = {
        after_seq: q.afterSeq, before_seq: q.beforeSeq, event: q.event, principal_id: q.principalId,
        action_id: q.actionId, since: q.since, until: q.until, limit: q.limit,
      };
      for (const [k, v] of Object.entries(map)) if (v !== undefined && v !== "") p.set(k, String(v));
      const qs = p.toString();
      const { body, headers } = await this.raw<AuditRecord[]>({ method: "GET", path: `/v1/audit/events${qs ? `?${qs}` : ""}`, retry: true });
      return { records: body, more: /rel="next"/.test(headers.get("link") ?? "") };
    },
    get: (seq: number) => this.call<AuditRecord>({ method: "GET", path: `/v1/audit/events/${seq}` }),
    verify: () => this.call<AuditVerify>({ method: "GET", path: "/v1/audit/verify" }),
  };

  // ---- transport ---------------------------------------------------------------------------------
  private async decide(id: string, verb: "approve" | "deny", planSha256?: string | null): Promise<Action> {
    try {
      return await this.call<Action>({ method: "POST", path: `/v1/actions/${encodeURIComponent(id)}/${verb}`,
        ...(planSha256 ? { body: { plan_sha256: planSha256 } } : {}) });
    } catch (e) {
      if (e instanceof OneMindError && e.status !== 0 && e.status < 500) throw e;
      let got: Action;
      try {
        got = await this.actions.get(id);
      } catch {
        throw new AmbiguousResultError(`${verb} may or may not have been applied; check the action`);
      }
      if (got.state !== "awaiting_approval" && this.principal && got.decided_by?.id === this.principal) return got;
      throw new AmbiguousResultError(`${verb} may or may not have been applied; the action is now ${got.state}`, got);
    }
  }

  /** One API call; returns the parsed JSON body. */
  async call<T>(r: Req): Promise<T> {
    return (await this.callWithHeaders<T>(r)).body;
  }

  /** One API call with its response headers, for paginated lists and other protocol metadata. */
  async callWithHeaders<T>(r: Req): Promise<{ body: T; headers: Headers }> {
    const req = { ...r, retry: r.retry ?? r.method === "GET" };
    try {
      return await this.raw<T>(req);
    } catch (e) {
      checkAborted(req.signal);
      const s = (this.signer || this.verification) && !req.headers?.[STEP_UP_HEADER] ? stepUpOf(e) : undefined;
      if (!s) throw e;
      const signal = req.signal;
      const continuation = signal ? {
        call: <T>(r: Req) => this.call<T>({ ...r, signal }),
      } : this;
      const grant = await completeStepUp(continuation, s, this.signer, { boxCode: this.boxCode, verification: this.verification, signal });
      return await this.raw<T>({ ...req, retry: false, headers: { ...req.headers, [STEP_UP_HEADER]: grant } });
    }
  }

  /** @internal */
  async authHeader(): Promise<Record<string, string>> {
    const t = await this.tokens.token();
    return t ? { Authorization: `Bearer ${t}` } : {};
  }

  /** @internal */
  checkTransport(): void {
    const u = new URL(this.baseUrl);
    if (u.protocol === "http:" && !["localhost", "127.0.0.1", "[::1]"].includes(u.hostname) && !this.warned) {
      this.warned = true;
      this.onWarning(`talking to ${u.host} over plain http: the token crosses the network unencrypted`);
    }
  }

  private async raw<T>(r: Req): Promise<{ body: T; headers: Headers }> {
    this.checkTransport();
    const attempts = r.retry ? this.attempts : 1;
    let refreshed = false;
    let last: unknown;
    for (let i = 0; i < attempts; i++) {
      if (i > 0) {
        const ra = last instanceof OneMindError ? last.retryAfterS : undefined;
        await this.sleep(ra ? ra * 1000 : Math.random() * Math.min(4000, 250 * 2 ** (i - 1)));
      }
      try {
        return await this.once<T>(r);
      } catch (e) {
        checkAborted(r.signal);
        last = e;
        if (e instanceof OneMindError && e.status === 401 && !refreshed && this.tokens.onUnauthenticated) {
          refreshed = true;
          if (await this.tokens.onUnauthenticated()) {
            i--;
            continue;
          }
        }
        const retryable = e instanceof NetworkError || (e instanceof OneMindError && RETRY_STATUSES.has(e.status));
        if (!retryable) throw e;
      }
    }
    throw last;
  }

  private async *legacyTurn(
    body: components["schemas"]["Turn"], key: string, signal?: AbortSignal,
  ): AsyncIterable<LegacyTurnEvent> {
    const ctrl = new AbortController();
    const abort = () => ctrl.abort(signal?.reason);
    checkAborted(signal);
    signal?.addEventListener("abort", abort, { once: true });
    const req: Req = {
      method: "POST", path: "/v1/legacy/turns", body,
      headers: { Accept: "application/x-ndjson", "Idempotency-Key": key },
    };
    try {
      this.checkTransport();
      let res = await this.fetchResponse(req, ctrl);
      if (res.status === 401 && this.tokens.onUnauthenticated) {
        if (await this.tokens.onUnauthenticated()) {
          void res.body?.cancel().catch(() => undefined);
          res = await this.fetchResponse(req, ctrl);
        }
      }
      if (!res.ok) {
        const error = await res.json().catch(() => undefined);
        checkAborted(ctrl.signal);
        throw this.responseError(res, error);
      }
      yield* readLegacyEvents(res, ctrl.signal);
    } finally {
      ctrl.abort();
      signal?.removeEventListener("abort", abort);
    }
  }

  private async legacySpeak(text: string, signal?: AbortSignal): Promise<Blob> {
    const ctrl = new AbortController();
    const abort = () => ctrl.abort(signal?.reason);
    checkAborted(signal);
    signal?.addEventListener("abort", abort, { once: true });
    const req: Req = { method: "POST", path: "/v1/legacy/speak", body: { text }, headers: { Accept: "audio/wav" } };
    try {
      this.checkTransport();
      let res = await this.fetchResponse(req, ctrl);
      if (res.status === 401 && this.tokens.onUnauthenticated && (await this.tokens.onUnauthenticated())) {
        res = await this.fetchResponse(req, ctrl);
      }
      if (!res.ok) {
        const error = await res.json().catch(() => undefined);
        checkAborted(ctrl.signal);
        throw this.responseError(res, error);
      }
      return await res.blob();
    } finally {
      ctrl.abort();
      signal?.removeEventListener("abort", abort);
    }
  }

  private async fetchResponse(r: Req, ctrl = new AbortController()): Promise<Response> {
    const signal = r.signal ?? ctrl.signal;
    checkAborted(signal);
    let timedOut = false;
    const timer = r.signal ? undefined : setTimeout(() => {
      timedOut = true;
      ctrl.abort();
    }, r.timeoutMs ?? this.timeoutMs);
    const started = Date.now();
    const pathOnly = r.path.split("?")[0] ?? r.path;
    let res: Response;
    try {
      const auth = await this.authHeader();
      checkAborted(r.signal);
      res = await this.fetchImpl(this.baseUrl + r.path, {
        method: r.method,
        headers: {
          Accept: "application/json",
          [PROTOCOL_HEADER]: String(PROTOCOL_VERSION),
          ...(r.body !== undefined ? { "Content-Type": "application/json" } : {}),
          ...(r.headers ?? {}),
          ...auth,
        },
        body: r.body !== undefined ? JSON.stringify(r.body) : undefined,
        signal,
        ...(r.redirect ? { redirect: r.redirect } : {}),
      });
    } catch {
      this.onTrace?.(r.method, pathOnly, 0, Date.now() - started);
      if (!timedOut) checkAborted(signal);
      throw new NetworkError(timedOut ? "request timed out" : "could not reach the hub", timedOut);
    } finally {
      clearTimeout(timer);
    }
    checkAborted(r.signal);
    this.onTrace?.(r.method, pathOnly, res.status, Date.now() - started);
    const date = res.headers.get("date");
    if (date && !Number.isNaN(Date.parse(date))) this.offsetMs = Date.parse(date) - Date.now();
    return res;
  }

  private responseError(res: Response, json: unknown): OneMindError {
    const b = json as { error?: string; message?: string; reason?: string; retry_after_s?: number; details?: unknown } | undefined;
    const ra = Number(res.headers.get("retry-after")) || b?.retry_after_s;
    if (b && typeof b.error === "string") {
      const details = Array.isArray(b.details) ? b.details.filter((d): d is Record<string, unknown> => !!d && typeof d === "object") : undefined;
      return errorFor(res.status, b.error, b.message ?? "", { reason: b.reason, retryAfterS: ra || undefined, details });
    }
    return errorFor(res.status, res.status === 404 ? "not_found" : "unexpected_response",
      `HTTP ${res.status} without the OneMind error body`, { retryAfterS: ra || undefined });
  }

  private async once<T>(r: Req): Promise<{ body: T; headers: Headers }> {
    const res = await this.fetchResponse(r);
    const text = await res.text();
    checkAborted(r.signal);
    let json: unknown;
    try {
      json = text ? JSON.parse(text) : undefined;
    } catch {
      json = undefined;
    }
    if (!res.ok) throw this.responseError(res, json);
    if (json === undefined && res.status !== 204) {
      throw new UnexpectedResponseError(res.status, "unexpected_response", "the hub did not answer with JSON (a proxy in the way?)");
    }
    return { body: json as T, headers: res.headers };
  }
}

function checkAborted(signal?: AbortSignal): void {
  if (!signal?.aborted) return;
  if (signal.reason !== undefined) throw signal.reason;
  const error = new Error("request aborted");
  error.name = "AbortError";
  throw error;
}

async function* readLegacyEvents(res: Response, signal: AbortSignal): AsyncIterable<LegacyTurnEvent> {
  const media = res.headers.get("content-type")?.split(";")[0]?.trim().toLowerCase();
  if (!res.body || media !== "application/x-ndjson") {
    void res.body?.cancel().catch(() => undefined);
    throw new UnexpectedResponseError(res.status, "unexpected_response", "the hub did not open a Legacy stream");
  }
  const reader = res.body.getReader();
  const cancel = () => { void reader.cancel().catch(() => undefined); };
  signal.addEventListener("abort", cancel, { once: true });
  const decoder = new TextDecoder();
  let pending = "";
  try {
    for (;;) {
      checkAborted(signal);
      let chunk: ReadableStreamReadResult<Uint8Array>;
      try {
        chunk = await reader.read();
      } catch {
        checkAborted(signal);
        throw new NetworkError("the Legacy stream closed");
      }
      checkAborted(signal);
      const lines = (pending + decoder.decode(chunk.value, { stream: !chunk.done })).split("\n");
      pending = chunk.done ? "" : lines.pop() ?? "";
      for (const line of lines) {
        checkAborted(signal);
        if (!line.trim()) continue;
        let event: LegacyTurnEvent;
        try {
          event = JSON.parse(line) as LegacyTurnEvent;
          if (!event || typeof event.type !== "string") throw new Error();
        } catch {
          throw new UnexpectedResponseError(res.status, "unexpected_response", "the hub sent an invalid Legacy event");
        }
        yield event;
        if (event.type === "done" || event.type === "error") return;
      }
      if (chunk.done) throw new NetworkError("the Legacy stream closed before the turn finished");
    }
  } finally {
    signal.removeEventListener("abort", cancel);
    cancel();
    reader.releaseLock();
  }
}

/** Absolute http(s) URL without a trailing slash; a bare host gets http:// (the mobile rule). */
export function normalizeHubUrl(input: string): string {
  let s = input.trim();
  if (!/^[a-z][a-z0-9+.-]*:\/\//i.test(s)) s = `http://${s}`;
  const u = new URL(s);
  if (u.protocol !== "http:" && u.protocol !== "https:") throw new Error(`onemind: hub URL must be http(s), got ${input}`);
  return `${u.protocol}//${u.host}${u.pathname.replace(/\/+$/, "")}`;
}

/** Read the opaque cursor from the hub's RFC 8288 next Link. Never follow the URL itself. */
export function nextCursor(headers: Headers): string | undefined {
  const match = /<([^>]+)>;\s*rel="next"/i.exec(headers.get("Link") ?? "");
  const query = match?.[1]?.split("?")[1]?.split("#")[0];
  return query ? new URLSearchParams(query).get("cursor") || undefined : undefined;
}

export function uuid4(): string {
  const c = globalThis.crypto;
  if (c?.randomUUID) return c.randomUUID();
  const b = new Uint8Array(16);
  c.getRandomValues(b);
  b[6] = (b[6]! & 0x0f) | 0x40;
  b[8] = (b[8]! & 0x3f) | 0x80;
  const h = [...b].map((x) => x.toString(16).padStart(2, "0")).join("");
  return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20)}`;
}
