// SPDX-License-Identifier: Apache-2.0
// The Files window's client for /v1/files/*. Paths are typed against the generated OpenAPI `paths`
// (a route renamed in core/ stops compiling here after `make -C sdk gen`); bodies use the generated
// `components` types. Responses are checked at the edge: the spec leaves most of them as `unknown`.
import { nextCursor, OneMind, OneMindError, PROTOCOL_HEADER, PROTOCOL_VERSION, type components, type paths } from '@onemind/sdk';
import { ApiError } from '../api/types';
import { getPasskey } from '../lib/webauthn';
import { askBoxCode } from '../lib/boxcode';
import { askVerification } from '../lib/verification';
import { approveWithStepUp } from '../lib/approve';
import { bearer } from '../lib/browserSession';
import { gatewayFetch } from '../lib/gateway';

const P = {
  roots: '/v1/files/roots',
  list: '/v1/files/list',
  preview: '/v1/files/preview',
  thumbnail: '/v1/files/thumbnail',
  details: '/v1/files/details',
  download: '/v1/files/download',
  ops: '/v1/files/ops',
  trash: '/v1/files/trash',
  trashEmpty: '/v1/files/trash/empty',
  grants: '/v1/files/grants',
  grant: '/v1/files/grants/{grant_id}',
  requests: '/v1/files/requests',
  approve: '/v1/files/requests/{request_id}/approve',
  approveOptions: '/v1/actions/{action_id}/approve-options',
  deny: '/v1/files/requests/{request_id}/deny',
  cancel: '/v1/files/requests/{request_id}/cancel',
  uploads: '/v1/files/uploads',
  shares: '/v1/files/shares',
  share: '/v1/files/shares/{share_id}',
} as const satisfies Record<string, keyof paths>;

// The Mac preview's SDK can predate this optional hub route. Decode its array at the edge.
const SHARE = { targets: '/v1/share/targets', send: '/v1/share', types: '/v1/share/types' } as const satisfies Record<string, keyof paths>;

type Json = Record<string, unknown>;
export type GrantBody = components['schemas']['GrantBody'];
/** An app that accepts a shared object of one type (GET /v1/share/targets). */
export type ShareTarget = components['schemas']['ShareTarget'];
export type HeldDownload = components['schemas']['HeldDownload'];
export type DownloadPlace = components['schemas']['DownloadPlace'];
export type ShareTargets = components['schemas']['ShareTargetsOut'];
export type ShareType = components['schemas']['ShareTypeOut'];
export type ShareBody = components['schemas']['ShareIn'];
export type ShareResult = components['schemas']['ShareOut'];

export interface FileRoot { root: string; kind: string; name: string; path: string; access: string; writable: boolean; used_bytes: number | null; quota_bytes: number | null; free_bytes: number | null }
export interface Entry { name: string; path: string; type: 'file' | 'dir' | string; size: number | null; mtime: string; /** ctime from the box, for the backup copy count; absent on an older gateway. */ changed_at?: string; mime?: string; hidden?: boolean }
export interface SmallerCopyPlan {
  id: string;
  root: string;
  folder: string;
  max_edge: number;
  cancelled: boolean;
  items: { source: string; destination: string; state: 'pending' | 'copied' | 'failed' | 'uncertain'; message?: string; retryable?: boolean }[];
}
export interface TrashItem { id: string; trash: 'home' | 'shared'; root: string; path: string; name: string; type: string; size: number; trashed_at: string; purge_at: string }
export interface Grant { id: string; subject: { kind: string; id: string }; slot: string | null; root: string; path: string; access: string; revoked_at: string | null }
export interface FileRequest { id: string; type: string; plan: { summary?: string; password?: boolean; items?: { root?: string; path?: string; hash?: string; kind?: string }[] }; risk: string; state: string; reason: string | null; requested_by: { id: string; kind: string }; expires_at: string; plan_sha256: string; deny_reason: string | null }
/** One space's limit: a person's home, or the shared space (person_id null). limit_bytes null means no limit.
 *  Hand-written because GET/PUT /v1/files/quotas declare no response_model, so the spec has no schema to
 *  generate from (the rows are checked at the edge below). Core follow-up: #1278. */
export interface Quota { person_id: string | null; root: string; limit_bytes: number | null; used_bytes: number }
/** One share link as the list returns it: never the secret (that comes once, at creation).
 *  Hand-written because GET/POST /v1/files/shares declare no response_model, so the spec has no schema to
 *  generate from (the rows are checked at the edge below). Core follow-up: #1278. */
export interface ShareLink { id: string; name: string; created_by: string; state: 'active' | 'expired' | 'revoked' | string; items: { kind: string; root?: string; path?: string; hidden?: boolean }[]; password: boolean; created_at: string; expires_at: string; opened_count: number }
export interface CreatedShare { id: string; state: 'awaiting_approval'; one_time: { token: string; path: string; url: string } }
type ShareLinkBody = Omit<components['schemas']['ShareBody'], 'items'> & { items: components['schemas']['ShareFileItem'][] };
/** One earlier copy of a file from the box's local snapshots (GET /v1/files/versions). */
export type FileVersion = components['schemas']['FileVersion'];
export type FileVersions = components['schemas']['FileVersions'];
export interface Preview { mime: string; kind: string; size: number; inline_safe: boolean; image?: { width: number; height: number } | null; text?: { excerpt: string; truncated: boolean } }

function obj(v: unknown, what: string): Json {
  if (!v || typeof v !== 'object' || Array.isArray(v)) throw new Error(`The hub returned an invalid ${what}.`);
  return v as Json;
}
function list<T>(v: unknown, what: string, ok: (j: Json) => boolean): T[] {
  if (!Array.isArray(v)) throw new Error(`The hub returned an invalid ${what} list.`);
  return v.map((x) => { const j = obj(x, what); if (!ok(j)) throw new Error(`The hub returned an invalid ${what}.`); return j as unknown as T; });
}
const str = (v: unknown) => typeof v === 'string';
function recentEntry(value: unknown) {
  const { id, root, path, name, type, size, mtime, changed_at, parent_id } = obj(value, 'recent file');
  if (!str(id) || !str(root) || !str(path) || !str(name) || type !== 'file' || typeof size !== 'number'
      || !str(mtime) || !str(changed_at) || (parent_id !== null && !str(parent_id))) {
    throw new Error('The hub returned an invalid recent file.');
  }
  return { id, root, path, name, type, size, mtime, changed_at, parent_id };
}
type RecentEntry = ReturnType<typeof recentEntry>;
const fill = (path: string, key: string, id: string) => path.replace(`{${key}}`, encodeURIComponent(id));

export function toApiError(e: unknown): unknown {
  if (e instanceof OneMindError) return new ApiError(e.status, e.status === 401 ? 'unauthenticated' : e.status === 403 ? 'permission_denied' : e.status === 409 ? 'stale_precondition' : 'unknown', e.message, e.reason, e.details);
  return e;
}
async function failure(res: Response): Promise<ApiError> {
  let b: { error?: string; message?: string; reason?: string } = {};
  try { b = await res.json(); } catch { /* not JSON */ }
  return new ApiError(res.status, res.status === 401 ? 'unauthenticated' : res.status === 403 ? 'permission_denied' : res.status === 409 ? 'stale_precondition' : 'unknown', b.message ?? `HTTP ${res.status}`, b.reason);
}
const q = (params: Record<string, string | undefined>): `?${string}` => {
  const s = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined) s.set(k, v);
  return `?${s}`;
};
/** tus Upload-Metadata value: base64 of the UTF-8 bytes. */
const b64 = (s: string) => { let bin = ''; for (const b of new TextEncoder().encode(s)) bin += String.fromCharCode(b); return btoa(bin); };
const CHUNK = 256 * 1024; // the gateway's default maximum HTTP request body
function uploadOffset(header: string | null, min: number, max: number): number {
  const value = header !== null && /^\d+$/.test(header) ? Number(header) : NaN;
  if (!Number.isSafeInteger(value) || value < min || value > max) {
    throw new ApiError(409, 'stale_precondition', 'The hub returned an invalid upload offset.');
  }
  return value;
}

/** Thrown by upload() when its signal is aborted: the person cancelled it. */
export class UploadCancelled extends Error {
  constructor() { super('The upload was cancelled.'); this.name = 'UploadCancelled'; }
}
export interface UploadOptions {
  /** Abort to stop sending; the caller then deletes what arrived with cancelUpload. */
  signal?: AbortSignal;
  /** The upload's id once the box has made it, so a cancel can delete the partial file. */
  onStarted?: (uploadId: string) => void;
}

export class FilesApi {
  private readonly sdk: OneMind;
  // The shared transport by default (lib/gateway.ts): a list read refused only for pace (429 with a short
  // Retry-After) is sent again instead of leaving the window on "HTTP 429 rate_limited" (golden path run 47290194896).
  constructor(private readonly token: string, private readonly fetchImpl: typeof fetch = gatewayFetch) {
    this.sdk = new OneMind({ baseUrl: window.location.origin, token, retries: 1, fetch: (...a) => this.fetchImpl(...a), stepUp: getPasskey, stepUpVerification: askVerification, boxCode: askBoxCode });
  }
  private async get(path: string) { try { return await this.sdk.call<unknown>({ method: 'GET', path }); } catch (e) { throw toApiError(e); } }
  private async post<T = unknown>(path: string, body: unknown, key?: string, timeoutMs?: number) {
    try { return await this.sdk.call<T>({ method: 'POST', path, body, retry: key !== undefined, headers: key ? { 'Idempotency-Key': key } : undefined, timeoutMs }); } catch (e) { throw toApiError(e); }
  }
  private auth = (extra: Record<string, string> = {}) => ({ ...bearer(this.token), [PROTOCOL_HEADER]: String(PROTOCOL_VERSION), ...extra });

  async roots() { return list<FileRoot>(await this.get(P.roots), 'space', (j) => str(j.root) && str(j.name)); }
  async list(root: string, path: string) { return list<Entry>(await this.get(P.list + q({ root, path, limit: '500' })), 'entry', (j) => str(j.name) && str(j.path) && str(j.type)); }
  async officeEditor() {
    try {
      return await this.sdk.call<components['schemas']['OfficeEngineView']>({ method: 'GET', path: '/v1/files/wopi/editor' });
    } catch (e) { throw toApiError(e); }
  }
  async openDocument(root: string, path: string) {
    try {
      return await this.sdk.call<components['schemas']['WopiTokenGrant']>({
        method: 'POST', path: '/v1/files/wopi/tokens', body: { root, path, editor: true },
      });
    } catch (e) { throw toApiError(e); }
  }
  async listPage(root: string, path: string, cursor?: string, limit?: number) {
    try {
      const { body, headers } = await this.sdk.callWithHeaders<unknown>({
        method: 'GET', path: P.list + q({ root, path, cursor, limit: limit === undefined ? undefined : String(limit) }),
      });
      const next = nextCursor(headers);
      if ((next && !/^[A-Za-z0-9_-]{1,64}$/.test(next)) || (!next && /rel\s*=\s*"?next"?/i.test(headers.get('Link') ?? ''))) {
        throw new Error('The hub returned an invalid folder cursor.');
      }
      return { entries: list<Entry>(body, 'entry', (j) => str(j.name) && str(j.path) && str(j.type)), next };
    } catch (e) { throw toApiError(e); }
  }
  /** Read a complete folder, or report that its complete listing could not be read. */
  async folder(root: string, path: string) {
    const entries = new Map<string, Entry>();
    const visited = new Set<string>();
    let cursor: string | undefined;
    do {
      const page = await this.listPage(root, path, cursor, 500);
      for (const entry of page.entries) {
        if (entries.has(entry.path)) throw new Error('The folder changed while it was being read. Refresh to try again.');
        entries.set(entry.path, entry);
      }
      cursor = page.next ?? undefined;
      if (cursor && (visited.has(cursor) || visited.size >= 40)) {
        throw new Error('Could not read the whole folder. Refresh to try again.');
      }
      if (cursor) visited.add(cursor);
    } while (cursor);
    return [...entries.values()];
  }
  async recentPage(cursor?: string) {
    try {
      const { body, headers } = await this.sdk.callWithHeaders<unknown>({
        method: 'GET', path: '/v1/files/recent' + q({ cursor, limit: '100' }),
      });
      const next = nextCursor(headers);
      if ((next && !/^[A-Za-z0-9_-]{1,256}$/.test(next)) || (!next && /rel\s*=\s*"?next"?/i.test(headers.get('Link') ?? ''))) {
        throw new Error('The hub returned an invalid recent files cursor.');
      }
      if (!Array.isArray(body)) throw new Error('The hub returned an invalid recent file list.');
      return { entries: body.map(recentEntry), next };
    } catch (e) { throw toApiError(e); }
  }
  /** Recent is a newest-first hub listing. An older hub has no route. */
  async recent() {
    const entries = new Map<string, RecentEntry>();
    const visited = new Set<string>();
    let cursor: string | undefined;
    for (let pageIndex = 0; pageIndex < 40; pageIndex++) {
      let page: Awaited<ReturnType<FilesApi['recentPage']>>;
      try { page = await this.recentPage(cursor); }
      catch (error) {
        if (!cursor && error instanceof ApiError && error.status === 404) return null;
        throw error;
      }
      for (const entry of page.entries) {
        const key = JSON.stringify([entry.root, entry.id]);
        if (!entries.has(key)) entries.set(key, entry);
      }
      if (!page.next) return [...entries.values()];
      if (visited.has(page.next)) {
        throw new Error('Could not read the whole recent files list. Try again.');
      }
      visited.add(page.next);
      cursor = page.next;
    }
    throw new Error('Could not read the whole recent files list. Try again.');
  }
  async stat(root: string, path: string): Promise<Entry> {
    const entry = obj(await this.get(`/v1/files/stat${q({ root, path })}` satisfies `${keyof paths}?${string}`), 'file entry');
    if (entry.root !== root || entry.path !== path || typeof entry.name !== 'string' || typeof entry.type !== 'string'
      || typeof entry.mtime !== 'string' || (entry.size !== null && typeof entry.size !== 'number')) {
      throw new Error('The hub returned an invalid file entry.');
    }
    return entry as unknown as Entry;
  }
  async preview(root: string, path: string) { return obj(await this.get(P.preview + q({ root, path })), 'preview') as unknown as Preview; }
  /** A small JPEG of a photo, made on the box in a sandbox (GET /v1/files/thumbnail). */
  async thumbnail(root: string, path: string, size = 256): Promise<Blob> {
    const res = await this.fetchImpl(P.thumbnail + q({ root, path, size: String(size) }), { headers: this.auth() });
    if (!res.ok) throw await failure(res);
    return res.blob();
  }
  /** What the box read from a photo (date, camera, place) or video (length, codecs); checked by the caller (GET /v1/files/details). */
  async details(root: string, path: string): Promise<unknown> { return this.get(P.details + q({ root, path })); }
  /** Owner only: every space's limit and use (GET /v1/files/quotas). */
  async quotas() {
    let out: unknown;
    try { out = await this.sdk.call<unknown>({ method: 'GET', path: '/v1/files/quotas' satisfies keyof paths }); } catch (e) { throw toApiError(e); }
    return list<Quota>(out, 'quota', (j) => str(j.root) && typeof j.used_bytes === 'number');
  }
  /** Owner only: set a person's limit in bytes, or null for no limit (PUT /v1/files/quotas/{person_id}). */
  async setQuota(personId: string, limitBytes: number | null) {
    try { return obj(await this.sdk.call<unknown>({ method: 'PUT', path: `/v1/files/quotas/${encodeURIComponent(personId)}`, body: { limit_bytes: limitBytes } }), 'quota') as unknown as Quota; } catch (e) { throw toApiError(e); }
  }
  /** Browser downloads held in quarantine: a person sees their own, an owner all (GET /v1/files/downloads). */
  async heldDownloads() {
    const out = obj(await this.get('/v1/files/downloads'), 'held download list');
    return list<HeldDownload>(out.items, 'held download', (j) => str(j.id) && str(j.name) && str(j.display_name) && str(j.message) && typeof j.size === 'number' && str(j.state));
  }
  /** Where one download is now: held, waiting for room, in Files with its place, or gone (GET /v1/files/downloads/{id}). */
  async downloadPlace(id: string) {
    const place = obj(await this.get(fill('/v1/files/downloads/{download_id}', 'download_id', id)), 'download');
    if (place.id !== id || !str(place.display_name) || !str(place.message) || !str(place.state)) throw new Error('The hub returned an invalid download.');
    return place as unknown as DownloadPlace;
  }
  /** Owner only: ask to move a held download into Files. Files an approval; nothing moves until it is approved. */
  async askReleaseDownload(id: string, key: string) {
    try {
      return await this.sdk.call<components['schemas']['Action']>({ method: 'POST', path: fill('/v1/files/downloads/{download_id}/release', 'download_id', id), retry: true, headers: { 'Idempotency-Key': key } });
    } catch (e) { throw toApiError(e); }
  }
  /** Delete a held download for good (the person who downloaded it, or an owner). */
  async discardDownload(id: string) {
    try { await this.sdk.call<unknown>({ method: 'DELETE', path: fill('/v1/files/downloads/{download_id}', 'download_id', id), retry: false }); } catch (e) { throw toApiError(e); }
  }
  /** Earlier copies of one file, newest first. `enabled` false means this box keeps no snapshot history. */
  async versions(root: string, path: string): Promise<FileVersions> {
    let out: unknown;
    try { out = await this.sdk.call<unknown>({ method: 'GET', path: `/v1/files/versions${q({ root, path })}` }); } catch (e) { throw toApiError(e); }
    const v = obj(out, 'version list');
    if (typeof v.enabled !== 'boolean' || typeof v.exists !== 'boolean') throw new Error('The hub returned an invalid version list.');
    return { ...v, versions: list<FileVersion>(v.versions, 'version', (j) => str(j.version) && str(j.taken_at) && typeof j.size === 'number') } as unknown as FileVersions;
  }
  /** Brings one earlier copy back as a new file next to the original; nothing is overwritten. */
  async restoreVersion(root: string, path: string, version: string) {
    return obj(await this.post(P.ops, { op: 'restore_version', root, path, version }), 'restored file') as unknown as Entry & { root: string; restored_from: string };
  }
  async smallerCopies(body: components['schemas']['PrepareSmallerCopiesOp'] | components['schemas']['RunSmallerCopyOp'] | components['schemas']['CancelSmallerCopiesOp']): Promise<SmallerCopyPlan> {
    // The socket-activated media unit has a 60 s runtime cap. Leave time for the gateway's receipt.
    const timeoutMs = body.op === 'run_smaller_copy' ? 65_000 : undefined;
    const { id, root, folder, max_edge, cancelled, items } = obj(await this.post(P.ops, body, undefined, timeoutMs), 'copy plan');
    if (!str(id) || !str(root) || !str(folder) || typeof max_edge !== 'number' || typeof cancelled !== 'boolean') {
      throw new Error('The hub returned an invalid copy plan.');
    }
    const entries = list<SmallerCopyPlan['items'][number]>(items, 'copy', item => str(item.source) && str(item.destination)
      && ['pending', 'copied', 'failed', 'uncertain'].some(state => state === item.state)
      && (item.message === undefined || str(item.message)) && (item.retryable === undefined || typeof item.retryable === 'boolean'));
    if (!entries.length || entries.length > 4 || ('plan_id' in body && body.plan_id !== id)) {
      throw new Error('The hub returned an invalid copy selection.');
    }
    return { id, root, folder, max_edge, cancelled, items: entries };
  }
  async rename(root: string, path: string, name: string) {
    return this.pendingRequest(await this.post(P.ops, { op: 'rename', root, path, name }));
  }
  async shares() { return list<ShareLink>(await this.get(P.shares), 'share link', (j) => str(j.id) && str(j.state) && str(j.expires_at)); }
  /** The URL comes back once when the request is filed. A retry could file a second request. */
  async createShare(body: ShareLinkBody) {
    const out = this.pendingRequest(await this.post(P.shares, body));
    const one = obj(out.one_time, 'share link secret');
    if (!str(one.url)) throw new Error('The hub returned an invalid share link.');
    return out as unknown as CreatedShare;
  }
  async revokeShare(id: string) {
    try {
      return this.pendingRequest(await this.sdk.call<unknown>({ method: 'DELETE', path: fill(P.share, 'share_id', id), retry: false }));
    } catch (e) { throw toApiError(e); }
  }
  private pendingRequest(data: unknown): Json & { id: string } {
    const r = obj(data, 'file request');
    if (typeof r.id !== 'string' || r.state !== 'awaiting_approval') throw new Error('The hub did not return a pending file request.');
    return { ...r, id: r.id };
  }
  async mkdir(root: string, path: string) { await this.post(P.ops, { op: 'mkdir', root, path }); }
  async move(from: { root: string; path: string }, to: { root: string; path: string }) {
    const data = obj(await this.post(P.ops, { op: 'move', ...from, to_root: to.root, to_path: to.path }), 'move result');
    if (data.root !== to.root || data.path !== to.path) throw new Error('The hub did not confirm where the file moved.');
    return data as unknown as Entry & { root: string };
  }
  async trash(root: string, path: string) {
    const data = await this.post(P.ops, { op: 'trash', root, path });
    // Older hubs may confirm the write without returning an ID we can safely restore.
    if (!data || typeof data !== 'object' || !('id' in data) || typeof data.id !== 'string') return undefined;
    return data.id;
  }
  async restore(trashId: string) { await this.post(P.ops, { op: 'restore_trash', trash_id: trashId }); }
  /** The "Send to" list for one type: switched-on apps you can see that accept it and hold its data grant. */
  async shareTargets(type: string) {
    const v = obj(await this.get(SHARE.targets + q({ type })), 'share targets') as unknown as ShareTargets;
    return list<ShareTarget>(v.targets, 'share target', (j) => str(j.app_id) && str(j.name) && Array.isArray(j.verbs));
  }
  /** What one app can hand another (note, task, file, ...) and the kind of data each needs the receiving app to be allowed. */
  async shareTypes() {
    const v = obj(await this.get(SHARE.types), 'share types');
    return list<ShareType>(v.types, 'share type', (j) => str(j.name) && str(j.title) && str(j.data_class));
  }
  /** Hand one object to one app: a reference, never the content. A repeated key replays the first share. */
  async shareSend(body: ShareBody, key: string) {
    return obj(await this.post(SHARE.send, body, key), 'share') as unknown as ShareResult;
  }
  async trashList(which: 'home' | 'shared') { return list<TrashItem>(await this.get(P.trash + q({ trash: which, limit: '500' })), 'trash item', (j) => str(j.id) && str(j.name)); }
  async grants() { return list<Grant>(await this.get(P.grants), 'grant', (j) => str(j.id) && str(j.root)); }
  async requests() { return list<FileRequest>(await this.get(P.requests), 'request', (j) => str(j.id) && str(j.state) && str(j.plan_sha256)); }
  /** One request as the box holds it now (GET /v1/files/requests/{request_id}): the plan an owner reviews is never a stale copy. */
  async request(id: string): Promise<FileRequest> {
    let out: unknown;
    try { out = await this.sdk.call<unknown>({ method: 'GET', path: `/v1/files/requests/${encodeURIComponent(id)}` }); } catch (e) { throw toApiError(e); }
    const r = obj(out, 'request');
    if (!str(r.id) || !str(r.state) || !str(r.plan_sha256) || !str(r.type) || !r.plan || typeof r.plan !== 'object') throw new Error('The hub returned an invalid request.');
    return r as unknown as FileRequest;
  }
  /** Files an approval request (approve stays false: a person decides it in the list). One key per logical request. */
  async requestGrant(body: Omit<GrantBody, 'approve'>, key: string) { return this.post(P.grants, { ...body, approve: false }, key); }
  async requestTrashEmpty(which: 'home' | 'shared', key: string) { return this.post(P.trashEmpty, { trash: which, approve: false }, key); }
  /** Approve the reviewed plan, confirming the sign-in when the request needs it. */
  async approve(r: FileRequest) {
    const path = fill(P.approve, 'request_id', r.id);
    try {
      return await this.post(path, { plan_sha256: r.plan_sha256 });
    } catch (e) {
      if (!(e instanceof ApiError) || e.reason !== 'step_up_required') throw e;
      return approveWithStepUp({
        approve: (_id, body) => this.post(path, body),
        approveOptions: (id, body) => this.post<components['schemas']['ApprovalChallenge']>(fill(P.approveOptions, 'action_id', id), body),
      }, r, { forceProof: true });
    }
  }
  async deny(id: string) { return this.post(fill(P.deny, 'request_id', id), {}); }
  async cancel(id: string) { return this.post(fill(P.cancel, 'request_id', id), undefined); }
  async revoke(id: string) {
    const res = await this.fetchImpl(fill(P.grant, 'grant_id', id), { method: 'DELETE', headers: this.auth() });
    if (!res.ok) throw await failure(res);
  }

  /** The file's bytes (inline=true for a browser-safe type), for a download or an image preview. */
  downloadUrl(root: string, path: string, inline = false) {
    return P.download + q({ root, path, inline: inline ? 'true' : undefined });
  }
  thumbnailUrl(root: string, path: string, size: number) {
    return P.thumbnail + q({ root, path, size: String(size) });
  }
  /** A native media element cannot send a bearer header. Match the cookie-only identity to the
   * Files account before rendering any credential-free endpoint. Never try the cookie for agents. */
  async cookieFor(person: string) {
    try {
      // Browser sign-in sets this readable companion alongside its HttpOnly cookie.
      // A bearer-only tab does not need a cookie-only request.
      if (!document.cookie.split(';').some(cookie => /^(?:__Host-)?onemind_csrf=/.test(cookie.trimStart()))) return false;
      const response = await fetch('/v1/me', { credentials: 'same-origin', cache: 'no-store', redirect: 'error' });
      if (!response.ok) return false;
      const me = await response.json() as components['schemas']['Me'];
      return me.principal?.kind === 'person' && me.principal.id === person && !!me.session;
    } catch { return false; }
  }
  /** Source excerpt for active document formats. Read a bounded amount even if Range is ignored. */
  async source(root: string, path: string, size: number, signal: AbortSignal) {
    const limit = 1024 * 1024;
    const response = await this.fetchImpl(this.downloadUrl(root, path), {
      headers: this.auth({ Range: `bytes=0-${limit - 1}` }), signal,
    });
    if (!response.ok) throw await failure(response);
    const reader = response.body?.getReader();
    if (!reader) return { excerpt: '', truncated: size > 0 };
    let remaining = limit;
    const parts: Uint8Array[] = [];
    try {
      while (remaining > 0) {
        const { value, done } = await reader.read();
        if (done) break;
        const chunk = value.subarray(0, remaining);
        parts.push(chunk);
        remaining -= chunk.byteLength;
      }
    } finally { await reader.cancel().catch(() => undefined); }
    const decoder = new TextDecoder();
    const excerpt = parts.map(chunk => decoder.decode(chunk, { stream: true })).join('') + (size > limit ? '' : decoder.decode());
    return { excerpt, truncated: size > limit };
  }
  async fetchBlob(root: string, path: string, inline = false): Promise<Blob> {
    const res = await this.fetchImpl(P.download + q({ root, path, inline: inline ? 'true' : undefined }), { headers: this.auth() });
    if (!res.ok) throw await failure(res);
    return res.blob();
  }

  /** Resumable upload (tus 1.0.0): create, then PATCH in chunks; a dropped chunk asks the hub for its offset and goes on. */
  async upload(file: File, root: string, dir: string, onProgress: (done: number) => void, overwrite = false, opts: UploadOptions = {}): Promise<string> {
    const { signal, onStarted } = opts;
    const stop = () => { if (signal?.aborted) throw new UploadCancelled(); };
    const tus = { 'Tus-Resumable': '1.0.0' };
    const meta = [`filename ${b64(file.name)}`, `root ${b64(root)}`, `path ${b64(dir)}`, ...(overwrite ? [`overwrite ${b64('1')}`] : [])].join(',');
    // The gateway refuses a request over the pace limit before it does any work, so asking again creates nothing twice.
    // The create step waits and retries like the chunks below; a busy desktop must not fail an upload the person just chose.
    const create = () => this.fetchImpl(P.uploads, { method: 'POST', headers: this.auth({ ...tus, 'Upload-Length': String(file.size), 'Upload-Metadata': meta }) });
    let made = await create();
    for (let tries = 0; made.status === 429 && tries < 3; tries++) {
      const seconds = Math.max(1, Math.min(10, Number(made.headers.get('Retry-After')) || 1));
      void made.body?.cancel().catch(() => undefined);
      await new Promise((resolve) => setTimeout(resolve, seconds * 1000));
      made = await create();
    }
    if (!made.ok) throw await failure(made);
    const location = new URL(made.headers.get('Location') ?? '', window.location.origin);
    if (location.origin !== window.location.origin || !/^\/v1\/files\/uploads\/upl_[0-9A-Z]+$/.test(location.pathname)) throw new Error('The hub returned an invalid upload location.');
    const id = location.pathname.slice('/v1/files/uploads'.length + 1);
    const where = location.pathname;
    onStarted?.(id);
    let offset = uploadOffset(made.headers.get('Upload-Offset') ?? '0', 0, file.size);
    let failures = 0;
    while (offset < file.size) {
      stop();
      const end = Math.min(offset + CHUNK, file.size);
      try {
        const res = await this.fetchImpl(`/v1/files/uploads/${id}`, { method: 'PATCH', signal, headers: this.auth({ ...tus, 'Upload-Offset': String(offset), 'Content-Type': 'application/offset+octet-stream' }), body: file.slice(offset, end) });
        if (res.status === 429 && failures++ < 3) {
          const seconds = Math.max(1, Math.min(60, Number(res.headers.get('Retry-After')) || 1));
          await new Promise((resolve) => setTimeout(resolve, seconds * 1000));
          continue;
        }
        if (!res.ok) throw await failure(res);
        offset = uploadOffset(res.headers.get('Upload-Offset'), offset + 1, end);
        failures = 0;
        onProgress(offset);
      } catch (e) {
        stop();
        if (e instanceof ApiError || ++failures > 3) throw e;
        const head = await this.fetchImpl(where, { method: 'HEAD', headers: this.auth(tus) });
        if (head.ok) offset = uploadOffset(head.headers.get('Upload-Offset'), offset, end);
      }
    }
    return where;
  }

  /** Stop an unfinished upload and delete what arrived (DELETE /v1/files/uploads/{upload_id}). One already gone is fine. */
  async cancelUpload(id: string) {
    if (!/^upl_[0-9A-Z]+$/.test(id)) throw new Error('Invalid upload.');
    const res = await this.fetchImpl(`/v1/files/uploads/${id}`, { method: 'DELETE', headers: this.auth({ 'Tus-Resumable': '1.0.0' }) });
    if (!res.ok && res.status !== 404) throw await failure(res);
  }

  async completedUpload(location: string) {
    const id = /^\/v1\/files\/uploads\/(upl_[0-9A-Z]+)$/.exec(location)?.[1];
    if (!id) throw new Error('Invalid upload location.');
    let out: unknown;
    try { out = await this.sdk.call<unknown>({ method: 'GET', path: `/v1/files/uploads/${id}` }); } catch (e) { throw toApiError(e); }
    const row = obj(out, 'upload');
    if (row.state !== 'done' || typeof row.id !== 'string' || location !== `/v1/files/uploads/${row.id}`
      || typeof row.length !== 'number' || !Number.isSafeInteger(row.length) || row.length < 1 || typeof row.sha256 !== 'string' || !/^[a-f0-9]{64}$/.test(row.sha256)) {
      throw new Error('The hub has not verified the whole file.');
    }
    return { upload_id: row.id, sha256: row.sha256, size_bytes: row.length };
  }
}

export function human(n: number | null | undefined): string {
  if (typeof n !== 'number' || !Number.isFinite(n)) return '';
  const u = ['B', 'KB', 'MB', 'GB', 'TB'];
  let i = 0, v = n;
  while (v >= 1000 && i < u.length - 1) { v /= 1000; i++; }
  return `${i === 0 ? v : v.toFixed(v < 10 ? 1 : 0)} ${u[i]}`;
}
